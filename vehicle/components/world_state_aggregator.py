'''Aggregate PX4 topic samples into a deterministic NED WorldState.'''

from __future__ import annotations

from datetime import UTC, datetime
from math import isfinite
from typing import Any

from vehicle.contracts.world_state_model import (
    GlobalPosition,
    LocalPositionReference,
    Vector3,
    WorldState,
    WorldStateFreshness,
)

_NON_FATAL_BATTERY_WARNINGS = frozenset({0, 1})

_NAV_STATE_NAMES = {
    0: 'MANUAL',
    1: 'ALTCTL',
    2: 'POSCTL',
    3: 'AUTO_MISSION',
    4: 'AUTO_LOITER',
    5: 'AUTO_RTL',
    6: 'POSITION_SLOW',
    7: 'FREE5',
    8: 'FREE4',
    9: 'FREE3',
    10: 'ACRO',
    11: 'FREE2',
    12: 'DESCEND',
    13: 'TERMINATION',
    14: 'OFFBOARD',
    15: 'STABILIZED',
    16: 'FREE1',
    17: 'AUTO_TAKEOFF',
    18: 'AUTO_LAND',
    19: 'AUTO_FOLLOW_TARGET',
    20: 'AUTO_PRECLAND',
    21: 'ORBIT',
    22: 'AUTO_VTOL_TAKEOFF',
    23: 'EXTERNAL1',
    24: 'EXTERNAL2',
    25: 'EXTERNAL3',
    26: 'EXTERNAL4',
    27: 'EXTERNAL5',
    28: 'EXTERNAL6',
    29: 'EXTERNAL7',
    30: 'EXTERNAL8',
}

_ACK_RESULT_NAMES = {
    0: 'ACCEPTED',
    1: 'TEMPORARILY_REJECTED',
    2: 'DENIED',
    3: 'UNSUPPORTED',
    4: 'FAILED',
    5: 'IN_PROGRESS',
    6: 'CANCELLED',
}


class WorldStateAggregator:
    '''收集 PX4 Topic 样本并生成统一状态。'''

    def __init__(self) -> None:
        '''初始化空状态聚合器；新鲜度由报文等级统一定义。'''

        self._local_position_reference: LocalPositionReference | None = None
        self._position_ned: Vector3 | None = None
        self._velocity_ned: Vector3 | None = None
        self._source_timestamp_us = 0
        self._armed = False
        self._landed: bool | None = None
        self._battery_percent: float | None = None
        self._battery_connected = False
        self._battery_valid = False
        self._battery_fault_free = False
        self._flight_mode: str | None = None
        self._nav_state: str | None = None
        self._position_valid = False
        self._home_valid = False
        self._home_position_wgs84: GlobalPosition | None = None
        self._home_position_ned_m: Vector3 | None = None
        self._failsafe_active = False
        self._gcs_connection_healthy = True
        self._preflight_checks_pass = False
        self._failure_detector_clear = True
        self._last_command_ack: str | None = None
        self._last_received_at: dict[str, datetime] = {}
        self._snapshot_sequence = 0

    @property
    def has_samples(self) -> bool:
        '''说明聚合器是否至少接收过一条 PX4 消息。'''

        return bool(self._last_received_at)

    def update_local_position(
        self, message: Any, received_at: datetime | None = None
    ) -> None:
        '''接收 PX4 VehicleLocalPosition 的 NED 位置和速度字段。'''

        self._position_ned = Vector3(x=message.x, y=message.y, z=message.z)
        self._velocity_ned = Vector3(x=message.vx, y=message.vy, z=message.vz)
        self._position_valid = bool(
            getattr(message, 'xy_valid', True) and getattr(message, 'z_valid', True)
        )
        self._local_position_reference = None
        if self._position_valid and getattr(message, 'xy_global', False) and getattr(message, 'z_global', False):
            try:
                self._local_position_reference = LocalPositionReference(
                    latitude_deg=message.ref_lat, longitude_deg=message.ref_lon,
                    altitude_amsl_m=message.ref_alt, reference_timestamp_us=message.ref_timestamp,
                    xy_reset_counter=message.xy_reset_counter)
            except (ValueError, AttributeError):
                pass  # 参考无效时清空，不能沿用前一帧原点。
        self._update_source_timestamp(message.timestamp)
        self._mark_received('local_position', received_at)

    def update_status(self, message: Any, received_at: datetime | None = None) -> None:
        '''接收 PX4 VehicleStatus 的解锁、导航和失效保护状态。'''

        self._armed = message.arming_state == message.ARMING_STATE_ARMED
        nav_state = getattr(message, 'nav_state', None)
        self._nav_state = str(nav_state) if nav_state is not None else None
        self._flight_mode = (
            _NAV_STATE_NAMES.get(nav_state, f'UNKNOWN_{nav_state}')
            if nav_state is not None
            else None
        )
        self._failsafe_active = bool(getattr(message, 'failsafe', False))
        self._gcs_connection_healthy = not bool(
            getattr(message, 'gcs_connection_lost', False)
            or getattr(message, 'high_latency_data_link_lost', False)
        )
        self._preflight_checks_pass = bool(
            getattr(message, 'pre_flight_checks_pass', False)
        )
        self._failure_detector_clear = getattr(message, 'failure_detector_status', 0) == 0
        self._update_source_timestamp(message.timestamp)
        self._mark_received('status', received_at)

    def update_land_detected(
        self, message: Any, received_at: datetime | None = None
    ) -> None:
        '''接收 PX4 VehicleLandDetected 的着陆状态。'''

        self._landed = bool(message.landed)
        self._update_source_timestamp(message.timestamp)
        self._mark_received('land_detected', received_at)

    def update_battery(self, message: Any, received_at: datetime | None = None) -> None:
        '''接收 PX4 BatteryStatus 并规范化剩余电量百分比。'''

        remaining = float(message.remaining)
        self._battery_connected = bool(message.connected)
        self._battery_valid = (
            self._battery_connected and isfinite(remaining) and 0.0 <= remaining <= 1.0
        )
        warning = int(getattr(message, 'warning', 0))
        self._battery_fault_free = (
            int(getattr(message, 'faults', 0)) == 0
            and warning in _NON_FATAL_BATTERY_WARNINGS
        )
        self._battery_percent = remaining * 100.0 if self._battery_valid else None
        self._update_source_timestamp(message.timestamp)
        self._mark_received('battery', received_at)

    def update_home_position(
        self, message: Any, received_at: datetime | None = None
    ) -> None:
        '''接收 PX4 HomePosition 并分别保存全局与局部 Home 参考。'''

        latitude_deg = float(getattr(message, 'lat', float('nan')))
        longitude_deg = float(getattr(message, 'lon', float('nan')))
        altitude_amsl_m = float(getattr(message, 'alt', float('nan')))
        self._home_valid = bool(
            message.valid_hpos
            and message.valid_alt
            and isfinite(latitude_deg)
            and isfinite(longitude_deg)
            and isfinite(altitude_amsl_m)
            and -90.0 <= latitude_deg <= 90.0
            and -180.0 <= longitude_deg <= 180.0
        )
        self._home_position_wgs84 = (
            GlobalPosition(
                latitude_deg=latitude_deg,
                longitude_deg=longitude_deg,
                altitude_amsl_m=altitude_amsl_m,
            )
            if self._home_valid
            else None
        )
        north_m = float(getattr(message, 'x', float('nan')))
        east_m = float(getattr(message, 'y', float('nan')))
        down_m = float(getattr(message, 'z', float('nan')))
        self._home_position_ned_m = (
            Vector3(x=north_m, y=east_m, z=down_m)
            if bool(getattr(message, 'valid_lpos', False))
            and all(map(isfinite, (north_m, east_m, down_m)))
            else None
        )
        self._update_source_timestamp(message.timestamp)
        self._mark_received('home_position', received_at)

    def update_command_ack(
        self, message: Any, received_at: datetime | None = None
    ) -> None:
        '''接收 PX4 VehicleCommandAck 并保存稳定的命令结果名称。'''

        result = int(message.result)
        result_name = _ACK_RESULT_NAMES.get(result, f'UNKNOWN_{result}')
        self._last_command_ack = f'{message.command}:{result_name}'
        self._update_source_timestamp(message.timestamp)
        self._mark_received('command_ack', received_at)

    def snapshot(self, snapshot_at: datetime | None = None) -> WorldState:
        '''逐项按等级检查报文，保留最旧消息年龄作为诊断。'''

        now = self._aware_time(snapshot_at)
        freshness = WorldStateFreshness(
            snapshot_at=now,
            local_position_received_at=self._last_received_at.get('local_position'),
            status_received_at=self._last_received_at.get('status'),
            battery_received_at=self._last_received_at.get('battery'),
            land_detected_received_at=self._last_received_at.get('land_detected'),
        )
        link_healthy = freshness.is_fresh(now)
        received_at = min(freshness.local_position_received_at or now,
                          freshness.status_received_at or now,
                          freshness.battery_received_at or now,
                          freshness.land_detected_received_at or now)
        state_age_ms = self._elapsed_ms(received_at, now)
        health_flags = {
            'local_position_fresh': freshness.local_position_is_fresh(now),
            'status_fresh': freshness.status_is_fresh(now),
            'battery_fresh': freshness.battery_is_fresh(now),
            'land_detected_fresh': freshness.land_detected_is_fresh(now),
            'position_valid': self._position_valid,
            'battery_connected': self._battery_connected,
            'battery_valid': self._battery_valid,
            'battery_fault_free': self._battery_fault_free,
            'home_valid': self._home_valid,
            'failsafe_clear': not self._failsafe_active,
            'gcs_connection_healthy': self._gcs_connection_healthy,
            'preflight_checks_pass': self._preflight_checks_pass,
            'failure_detector_clear': self._failure_detector_clear,
            'command_ack_received': self._last_command_ack is not None,
        }
        health_flags['runtime_healthy'] = bool(
            link_healthy
            and self._position_valid
            and self._battery_valid
            and self._battery_fault_free
            and not self._failsafe_active
            and self._failure_detector_clear
        )
        self._snapshot_sequence += 1

        return WorldState(
            state_id=f'state-{self._source_timestamp_us}-{self._snapshot_sequence}',
            source_timestamp_us=self._source_timestamp_us,
            received_at=received_at,
            state_age_ms=state_age_ms,
            freshness=freshness,
            position_ned_m=self._position_ned,
            velocity_ned_mps=self._velocity_ned,
            battery_percent=self._battery_percent,
            armed=self._armed,
            landed=self._landed,
            flight_mode=self._flight_mode,
            nav_state=self._nav_state,
            position_valid=self._position_valid,
            home_valid=self._home_valid,
            home_position_wgs84=self._home_position_wgs84,
            home_position_ned_m=self._home_position_ned_m,
            local_position_reference=self._local_position_reference,
            failsafe_active=self._failsafe_active,
            link_healthy=link_healthy,
            last_command_ack=self._last_command_ack,
            health_flags=health_flags,
        )

    def _update_source_timestamp(self, timestamp_us: int) -> None:
        '''保留本轮聚合状态中最新的 PX4 源时间戳。'''

        self._source_timestamp_us = max(self._source_timestamp_us, timestamp_us)

    def _mark_received(self, topic: str, received_at: datetime | None) -> None:
        '''记录 Topic 在 Adapter 中的实际接收时间。'''

        self._last_received_at[topic] = self._aware_time(received_at)

    @staticmethod
    def _aware_time(value: datetime | None) -> datetime:
        '''返回有时区时间，并拒绝含义不明确的 naive datetime。'''

        result = value or datetime.now(UTC)
        if result.tzinfo is None:
            raise ValueError('received_at must include a timezone')
        return result

    @staticmethod
    def _elapsed_ms(start: datetime, end: datetime) -> int:
        '''计算非负毫秒时间差。'''

        elapsed = end - start
        if elapsed.total_seconds() <= 0:
            return 0
        return elapsed.days * 86_400_000 + elapsed.seconds * 1000 + elapsed.microseconds // 1000
