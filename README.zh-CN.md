# simpler — Simple Runtime

[English](README.md) | **简体中文**

**让运行时编写更简单。**

面向 Ascend 设备的模块化运行时，用于构建和执行任务依赖图，协调 AICPU 与 AICore 执行。三个独立编译的程序（Host `.so`、AICPU `.so`、AICore `.o`）通过清晰定义的 API 协同工作。

## i5 Qwen decode 实验

本次 profile-tail 实验标记为 **i5**。三组配对实验相对 native Shared 无收益，
配对 device wall 中位变化为 +0.780%；完整 golden、hash 和激活验证均通过。
见[实验报告与复现证据](results/i5-qwen-fast-20261209-card5/README.zh-CN.md)。

## simpler 在技术栈中的位置

simpler 是 [hw-native-sys](https://github.com/hw-native-sys) 技术栈中的一层。下图中的仓库从左到右依次依赖：

```text
pto-isa ──▶ simpler ──▶ pypto ──▶ pypto-lib ──▶ pypto-serving
(tile ISA)  (runtime)  (compiler)  (kernels)    (serving)
                ▲
             PTOAS (assembler, installed globally)
```

**simpler 负责**运行时侧的任务编排与派发：DAG 提交、AICPU/host 调度器、Worker 与设备生命周期、Host↔device 握手，以及读取这些信息的 DFX/性能分析工具。**simpler 不负责** kernel 主体、tile ISA、图编译或模型/服务逻辑——这些属于下列仓库。

| 仓库 | 负责内容 | 与 simpler 的关系 |
| ---------- | ---- | ------------------- |
| [pto-isa](https://github.com/hw-native-sys/pto-isa) | PTO tile 虚拟 ISA 及其 C++ tile 指令库 | 构建时依赖：`examples/` 中的 AICore kernel 会包含其头文件；版本由 [`pto_isa.pin`](pto_isa.pin) 固定 |
| [PTOAS](https://github.com/hw-native-sys/PTOAS) | `ptoas`——基于 MLIR 的汇编器/优化器，将 PTO 字节码 lowering 为设备代码 | 在开发机和 CI 上作为全局二进制提供；simpler 不构建也不内置它 |
| [pypto](https://github.com/hw-native-sys/pypto) | Tensor/Tile 编程框架与编译器（Python 前端 → PTO IR → 设备代码） | 将 simpler 作为 `runtime/` 子模块内置，并通过 simpler 的 Python API 驱动它 |
| [pypto-lib](https://github.com/hw-native-sys/pypto-lib) | Tensor 级 kernel 与端到端模型实现（Qwen3、DeepSeek） | pypto + simpler 的使用方；跨仓库性能与回归负载的来源 |
| [pypto-serving](https://github.com/hw-native-sys/pypto-serving) | LLM 推理服务与独立模型 runner | 技术栈顶层——通过完整 serving 路径使用 simpler |
| [pypto_top_level_documents](https://github.com/hw-native-sys/pypto_top_level_documents) | 跨仓库设计文档与提案 | 记录跨多个仓库的运行时设计 |

要在本 simpler checkout 上运行上述任一仓库的负载，见 [`.claude/skills/multi-repo-setup/SKILL.md`](.claude/skills/multi-repo-setup/SKILL.md)。

## 快速开始

```bash
# 克隆仓库
git clone <repo-url>
cd simpler

# 安装（推荐使用 venv——见 `.claude/rules/venv-isolation.md`）
pip install --no-build-isolation -e '.[test]'

# 运行 vector 示例（仿真，无需硬件）
python examples/a2a3/tensormap_and_ringbuffer/vector_example/test_vector_example.py -p a2a3sim --manual include
```

首次运行会自动克隆 PTO ISA 头文件。手动配置与故障排查见 [Getting Started](docs/getting-started.md)。

## 平台

| 平台 | 说明 | 依赖 |
| -------- | ----------- | ------------ |
| `a2a3` | 真实 Ascend A2/A3 硬件 | CANN toolkit（ccec、aarch64 交叉编译器） |
| `a2a3sim` | 基于线程的 A2/A3 仿真 | 仅需 gcc/g++（无需 Ascend SDK） |
| `a5` | 真实 Ascend A5 硬件 | CANN toolkit（ccec、aarch64 交叉编译器） |
| `a5sim` | 基于线程的 A5 仿真 | 仅需 gcc/g++（无需 Ascend SDK） |

## 运行时变体

`src/{arch}/runtime/` 下有两个运行时，各自使用不同的建图策略：

| 运行时 | 建图位置 | 适用场景 |
| ------- | -------------- | -------- |
| `host_build_graph` | Host CPU | 开发、调试 |
| `tensormap_and_ringbuffer` | AICPU（设备侧） | 生产负载 |

按架构查看运行时文档：[a2a3](src/a2a3/docs/runtimes.md)、[a5](src/a5/docs/runtimes.md)。

## 测试

```bash
# 仿真 scene test（无需硬件）
pytest examples tests/st --platform a2a3sim

# 硬件 scene test（需要 Ascend 设备）
# SDMA 用例按 marker 隔离，与 CI 一致；用 -m sdma 单独运行
pytest examples tests/st -m "not sdma" --platform a2a3 --device 4-7

# Python 单元测试
pytest tests/ut -m "not requires_hardware" -v

# C++ 单元测试
cmake -B tests/ut/cpp/build -S tests/ut/cpp && cmake --build tests/ut/cpp/build && ctest --test-dir tests/ut/cpp/build --output-on-failure
```

详见 [Testing Guide](docs/testing.md)。

## 环境配置

```bash
source /usr/local/Ascend/ascend-toolkit/latest/bin/setenv.bash
export ASCEND_HOME_PATH=/usr/local/Ascend/ascend-toolkit/latest
```

## 文档

要在 simpler **之上**构建？从 **[docs/user/](docs/user/README.md)** 开始——包含 how-to 指南以及 Python 与 CLI 参考。**[docs/README.md](docs/README.md) 索引了所有文档**，按任务分组。入口如下：

| 文档 | 说明 |
| -------- | ----------- |
| [Capability Survey](docs/capability-survey.md) | 状态快照：拓扑（L2→L4）、CANN 启动与通信引擎中已交付、门控或仅设计的内容 |
| [Chip-Level Architecture](docs/chip-level-arch.md) | L2 单芯片：三程序模型（host/AICPU/AICore）、API 层、握手协议 |
| [Hierarchical Level Runtime](docs/hierarchical-level-runtime.md) | L0–L6 层级模型、组件组合（Orchestrator / Scheduler / Worker） |
| [Task Flow](docs/task-flow.md) | 端到端数据流：Callable / TaskArgs / CallConfig 句柄、IWorker 接口 |
| [Orchestrator](docs/orchestrator.md) | DAG 提交内部机制：提交流程、TensorMap、Scope、Ring、任务状态机 |
| [Scheduler](docs/scheduler.md) | DAG 派发内部机制：wiring/ready/completion 队列、派发循环 |
| [Worker Manager](docs/worker-manager.md) | Worker 池、WorkerThread、THREAD/PROCESS 模式、fork + mailbox 机制 |
| [Getting Started](docs/getting-started.md) | 配置、前置条件、构建流程、参数 |
| [Developer Guide](docs/developer-guide.md) | 目录结构、角色归属、约定 |
| [Testing Guide](docs/testing.md) | CI 流水线、测试类型、编写新测试 |

### 按架构划分的文档

| 文档 | a2a3 架构 | a5 架构 |
| -------- | --------- | ------- |
| 运行时 | [a2a3/docs/runtimes.md](src/a2a3/docs/runtimes.md) | [a5/docs/runtimes.md](src/a5/docs/runtimes.md) |
| 平台 | [a2a3/docs/platform.md](src/a2a3/docs/platform.md) | [a5/docs/platform.md](src/a5/docs/platform.md) |

## 许可证

本项目采用 **CANN Open Software License Agreement Version 2.0**。完整许可证文本见 [LICENSE](LICENSE)。

## 参考

- [src/a2a3/platform/](src/a2a3/platform/) - 平台实现
- [src/a2a3/runtime/](src/a2a3/runtime/) - 运行时实现
- [examples/](examples/README.md) - 可运行示例，已建立索引：`workers/` 为原始 `Worker` API，`a2a3/` 与 `a5/` 为 `@scene_test` kernel
- [simpler_setup/](simpler_setup/) - SceneTestCase 框架、运行时构建器、kernel 编译器
- [python/](python/) - Python binding 与用户侧运行时 API
