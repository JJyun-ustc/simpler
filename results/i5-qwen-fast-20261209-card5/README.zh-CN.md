# Qwen3-14B decode：第一版 profile-tail A/B

本次所有正确性和计时均为物理卡 5 的新进程运行；旧卡 6 数据只用于建 profile，不作为性能样本。三组完整 golden 均通过，所有 37 个计算 hash 一致。

| arm | device wall (ms) | effective (ms) | host wall / invocation (ms) | orch (ms) | sched (ms) |
|---|---:|---:|---:|---:|---:|
| native | 35.5128 | 35.1009 | 36.7977 | 7.9044 | 35.0857 |
| hint-off | 35.6792 | 35.2696 | 36.9534 | 8.2039 | 35.2560 |
| hint-on | 35.8203 | 35.4252 | 37.1181 | 8.2607 | 35.3970 |

每 arm 每 cycle 独立进程，`--rounds 20 --skip-golden`；前 2 轮预热，其余 18 轮全部计入。共 3 cycle，顺序 native/off/on、on/off/native、native/off/on。没有按速度筛轮。完整进程 wall（含初始化/编译/上传）保留在每个 `exit.json` 和 `summary.json` 中，不与每次执行的 host wall 混用。

| 配对差值（负数更快） | cycle 1 (ms) | cycle 2 (ms) | cycle 3 (ms) | 中位差值 (ms) | 中位相对差值 |
|---|---:|---:|---:|---:|---:|
| hint-off minus native | +0.1316 | +0.3662 | +0.1056 | +0.1316 | +0.370% |
| hint-on minus native | +0.2772 | +0.2436 | +0.4862 | +0.2772 | +0.780% |
| hint-on minus hint-off | +0.1456 | -0.1226 | +0.3806 | +0.1456 | +0.408% |

结论：无收益/回退。 hint-on 相对 native 的配对中位变化为 +0.780%，相对 hint-off 为 +0.408%。未根据结果调整模型或挑选最快轮。

## 实现与映射

这版实现的是 profile-guided tail-only，不是 own-service-band fallback。使用旧 calibration/session-1..3 的执行段：每任务服务时间取三次 `最后实际 finish - 首次实际 dispatch/start` 的最小值；level-1 没有每任务 ready 时间，未恢复 ready 队列时长，也从不以 `dispatch - ready` 作为服务。沿同批 `diagnostic/native/deps.json` 的实际 wait 边反向计算 `tail(v)=max(service(u)+tail(u))`，dummy/allocator 无执行服务取 0。输入文件及 hash 在 `profile.json` 中。

2 µs tick（50 MHz 下 100 cycles）；tail_lower=floor、tail_upper=ceil，围住该 profile 点估计，非统计置信区间或最坏界。模型可表示上界未知/溢出为 0xFFFF；本固定 profile 无溢出。domain=1，block bands=0。predecessor_delay=255，禁用 early 提升；ready 可提升。36 个静态 submit 点、10,604 个动态计算任务，逐 compute-submit 顺序注入，kernel tuple/block 数不符返回 domain=0。诊断精确比对提交顺序、TaskId、kernel tuple、block 数。

选择器只比较 candidate tail_lower 与前缀最大 tail_upper，前缀 unknown 为墙，严格大于 +1 tick、逻辑序号差≤32；每 pop 至多一个提升。原同 shape/ring/full mask、sync-start 跳过、完整 MIX cluster、已领取/staged block 不迁移和 CAS 领取协议保持。

## 激活与正确性

- promotion=51；同线程后续 CAS claim 匹配=51；其中 start=0 首块匹配=20。
- 日志观察到的带 hint 任务=10564/10604，fallback=0；sync-start 任务=40，drain 路径未输出 I1_CLAIM 的任务=40。
- 已记录 CAS range 覆盖各自逻辑 block，无重叠/空洞；实际依赖/retention 边一致，组件数完整、单核执行无重叠、scheduler 记录 dropped=0。表映射、全部选择和领取原文在 `diagnostic/activation.json`。
- 8B ABI 编译断言通过；100,000 次安全检查含 23,511 次非平凡提升；MIX admission 72 cases、scheduler diagnostics 15 cases、early deferred completion 9 cases 通过（共 96，见 build/）。

## 环境、限制与复现

native 使用从既有只读资产独立安装的 b830d664 native wheel。hint-off/on 使用本次同一份新构建 runtime；hint-off 的 default domain=0。两个 venv 的 package 根和每次加载信息、37 个 compute hash 都有记录；计算 kernel 的 source 与 CANN 编译器相同，37 份序列化计算 kernel 产物逐字节一致（SHA256/导出文件在 `compute-artifacts/` 与 `fingerprints.json`）。未修改受保护 worktree 或旧结果。

可见硬件为物理卡 5 / logical 0，910B2，64 GiB HBM；fixture 约 38 GiB，单次只占一个 die。每次先运行 onboard-arch-precheck。task-submit 不存在，全部串行 unlocked，不具备跨容器排他性。CANN TSD 初始化曾耗时约 125 秒后成功；构建时默认 A5 探测不兼容，改用已有 A2/A3 target；这些过程耗时不计为 device wall。

这是一份固定 workload 的经验 profile，不声称 closed-chain 编译器证明，也未引入 own-service/full-R 消融。早派发提升和长期统计验证尚未覆盖。

复现：`make_profile.py` 生成表与注入；`run_case.py` 启动单 case（每次独立进程）；`measure.py` 跑三组配对 cycle；`summarize.py` 重算本报告。完整 argv 在 `commands.log` 和每 case 的 `command.json`。源码补丁、构建日志、fingerprints 和受保护文件校验随结果保存。
