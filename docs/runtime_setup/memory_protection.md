# 演示进程的内存保护

## 设置

仿真、相机桥、任务台和 Baylands 任务启动脚本统一进入用户级 `flightdemo.slice`，所有实例及其子进程共享以下限制：

- MemoryHigh：2560 MiB；超过后系统加强回收并限制分配速度。
- MemoryMax：3072 MiB；回收仍不足时触发该组的内存不足处理。
- MemorySwapMax：256 MiB；限制本组交换空间用量。
- 每次启动的 scope 使用 OOMPolicy=kill；发生内存不足处理时停止该次启动及其子进程。不同终端独立启动的其他 scope 不保证同时退出，但仍共享总上限。

限制由 `scripts/run_memory_guard.sh` 在启动前配置并核对；配置失败就拒绝启动。配置为用户级运行时设置，重启后由下一次启动重新设置。不修改桌面、浏览器和其他应用的限制，不迁移已运行的进程。直接运行 Python、Gazebo 或其他裸命令不会自动进入限制组。

其他演示命令（包括独立 Gazebo 窗口、专用浏览器实例）使用：

```bash
bash scripts/run_memory_guard.sh <命令> <参数>
```

浏览器必须使用专用用户目录，避免命令转发给组外已经运行的浏览器。当前选择优先保护桌面，校园场景如果超过 3 GiB 会停止，尚未验证该容量能承载完整任务。

这是开发机资源保护，不是飞行安全措施。真实飞机不能依靠结束进程保障安全。需要查看状态或手动停止本组时使用：

```bash
systemctl --user show flightdemo.slice -p MemoryCurrent -p MemoryHigh -p MemoryMax -p MemorySwapMax
systemctl --user stop flightdemo.slice
```

## 回滚

撤回各启动脚本对保护脚本的调用；运行中的限制组先正常结束。没有运行项目进程后可停止该 slice，并将运行时 MemoryHigh、MemoryMax、MemorySwapMax 恢复为 infinity、MemoryOOMGroup 恢复为 no。不要在仿真运行中解除限制。

## 本机验证（2026-12-04）

实际保护入口进入 `flightdemo.slice` 下的 scope，三项限额核对一致，scope 的 `memory.oom.group` 为 1。独立 64 MiB 测试 scope 分配 128 MiB 后被系统以 SIGKILL 结束，同 scope 的等待子进程也不再运行；没有启动仿真。任务台正式启动脚本的 `--help` 在限制组内通过，五个脚本的 Bash 语法与 diff 检查通过。

当前 systemd 255 不接受 `MemoryOOMGroup` 属性，首次配置被拒绝且未启动负载；改用本机支持的 scope `OOMPolicy=kill` 后，核对了内核实际设置与超限行为。证据：[验证结果](../../artifacts/memory_protection_01/test_temp_result.json)、[验证脚本](../../artifacts/memory_protection_01/test_temp_verify.py)。未验证校园仿真在此限额下的可用性，也未给现有组外进程追加限制。
