# Autonomous Flight Agent

Autonomous Flight Agent targets the [ROS-LLM](https://github.com/huawei-noah/HEBO/tree/master/ROSLLM) human-input, observation, behavior, execution, and feedback loop on a flight robot using ROS 2 Jazzy, PX4, and Gazebo. The target preserves that orchestration; flight-specific safety checks and PX4 execution live inside atomic actions. This is not a claim that the current code is a ROS 2 port of ROS-LLM or already has the same production call chain.

The project has completed **M3 — Deterministic Flight Skill Executor** and is working on **M4 — Mission Contract + Safety Supervisor**. [SPEC_DEV.md](SPEC_DEV.md) holds the overall design; [AGENT.md](AGENT.md) defines project rules. Detailed interfaces, complex-module designs, phase plans, and architectural decisions live in `contracts/`, `modules/`, `plans/`, and `ADR/` respectively. Evaluation supporting docs remain in `docs/eval_doc/`.

## Project Value

Traditional flight control already solves stabilization, navigation, waypoint execution, geofencing, and failsafe behavior well. This project focuses on the layer above that: turning a semantic mission goal into a safe, verifiable sequence of flight skills.

The target is a closed-loop flight agent that can:

- understand natural-language mission intent;
- compose existing deterministic flight skills such as Takeoff, GoTo, Hold, RTL, and Land;
- stop a failed action sequence, report the result and new observation, then use the operator's next feedback to produce a corrected behavior;
- separate non-deterministic LLM planning from deterministic safety checks;
- verify success from observed vehicle state instead of trusting tool calls or PX4 ACK alone;
- produce traceable evaluation artifacts for task success, safety, recovery, and ablation.

The system is not intended to replace PX4 or low-level flight control. PX4 remains responsible for flight stability, commander behavior, native geofence, and failsafe logic. The agent decides what mission-level action should be proposed next; the safety supervisor decides whether it may execute. ROS-LLM's public implementation uses ROS Noetic; this project retains ROS 2 Jazzy and adapts the architecture and core workflow rather than switching ROS versions.

## Technical Stack

- **Flight runtime:** PX4 SITL, ROS2, uXRCE-DDS
- **Simulator:** Gazebo Harmonic
- **Vehicle target:** x500 multicopter
- **ROS integration:** `rclpy`, `px4_msgs`, ROS2 adapter boundary
- **Agent core:** Python 3.12, Pydantic contracts, typed backend protocols
- **Planning:** LLM provider abstraction with structured skill proposals
- **Safety:** deterministic Mission Contract and Safety Supervisor
- **Action completion:** flight atomic-action services determine completion from vehicle state through the Backend
- **Feedback:** human-guided correction after each completed or failed behavior; flight-specific deterministic safety response inside the execution boundary
- **Mission sets:** schema-driven dev / validation / frozen-test cases
- **Evaluation harness:** unit/contract/safety tests, agent simulation, PX4/Gazebo frozen mission set
- **Tooling:** `uv`, pytest, mypy, ruff, Docker / Docker Compose

## Target Architecture

```text
Initial observation -> human input + atomic-action library -> Agent/LLM behavior
-> Behavior Executor calls atomic actions in sequence, stopping at first failure
-> Flight atomic action: Safety Gate -> ROS 2/PX4 -> state-based result
-> Behavior result -> new observation -> wait for next human input
```

LLM output is limited to mission-level planning and skill selection. The agent must not output actuator commands, body-rate commands, thrust commands, or maintain real-time control loops.

## Current Goal

After the fixed-scene M6 functional work, [M7](plans/M7.md) focuses on one useful task: find a building by its map place name, obtain missing task information, inspect its rooftop for people, deliver evidence, and return home. [M8](plans/M8.md) will evaluate the ability to complete this class of task using the [evaluation design](docs/eval_doc/v1_evaluation.md). Expected action sequences and loop counts are examples, not hard-coded Agent behavior.

The currently implemented human-driven loop remains:

```text
Initial observation -> Human mission/feedback -> Model-selected behavior
-> Behavior Executor -> Safety-gated flight atomic actions -> PX4
-> Behavior result -> New observation -> Next human input
```

## Repository Status

M0-M3 are complete; M4 is in progress. Planned directories and interfaces in the spec should not be treated as implemented until the corresponding milestone DoD is complete.

Current implemented foundations include:

- project metadata and `uv` lockfile;
- mission-set schemas, validation, and evaluation split rules;
- ROS 2 Jazzy / PX4 / Gazebo SITL integration;
- vehicle state aggregation and trace recording;
- deterministic flight skills and execution backend;
- safety-gated flight action services and a human-driven ROS service loop verified with a fixed LLM and external dependency substitutes;
- a separate M3 scripted PX4 debug entry, outside the Safety Gate.

## Evaluation Boundary

Planned metrics such as Task Success, Hard Safety Violation Rate, and Recovery Success are not claimed results yet. They must be replaced by real numbers from versioned evaluation reports, tied to a Git commit, environment manifest, model/prompt version, safety policy version, PX4 commit, and frozen mission set.

## Module layout and build

The repository is organized by robot capability: `agent`, `behavior_executor`,
`safety`, `vehicle`, `camera`, `perception`, `map`, and `tracing`.
Each capability keeps its ROS nodes under `adapters/ros2`, concrete helpers under
`components`, orchestration under `workflows`, and executable lifecycle code
(including node creation) under `entrypoints`. Layers are created only when used.
Shared messages and protocol translation live in `communication`.

From the repository root:

```bash
bash scripts/build_workspace.sh
source /opt/ros/jazzy/setup.bash
source communication/install/setup.bash
bash scripts/test_workspace.sh -q tests
```

All Python executables are registered in the ROS package `autonomous_flight_agent`;
for example `ros2 run autonomous_flight_agent ros_agent_srv`. The executable names
and ROS service contracts are unchanged. UI launchers remain
`scripts/start_operator_ui.sh` and `scripts/start_baylands_task.sh`.
The default regression command excludes tests marked `sitl`; live paid-model tests
still require explicit opt-in. Migration details and evidence are in
[the refactor record](plans/robot-system-refactor.md).
