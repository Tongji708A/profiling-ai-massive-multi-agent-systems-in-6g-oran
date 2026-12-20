# AFS 复现套件快速上手

这个包用两条路径回答两个问题。想知道 AFS 能不能用在自己的 Agent 上，可以先换输入、看每一步在哪里执行。想核对论文数字，可以从随包记录重建结果表。

[公开的 AFS 源码](../software)采用 Apache-2.0 许可。这里另外提供随仓库提供的实验记录和复演工具，公开代码的许可不扩展到历史实验数据、论文或第三方材料。

## 第一次运行

解压后进入本文件所在的目录，使用 Python 3.10 或更新版本。默认检查只需要标准库，不连接实验室，也不下载模型。请保留一份未改动的副本用于验收。

~~~sh
python review.py --out receipt.json
~~~

程序会说明委托执行是否让更多正确答案赶上截止时间，实时业务的尾时延是否越界，以及在相同的终端修复策略下 AFS-C 和缓存 RPC 有何差别。具体数值和文件摘要存入 `receipt.json`。再次运行请换一个文件名或省略 `--out`。只运行软件示例和接口检查可用 `python review.py --quick`。

## 换成自己的任务

~~~sh
python run.py demo
python run.py replay --adapter examples/custom.py --trace examples/workorder.json
python run.py plan profiles/edge.json
~~~

第一个示例中，传感器第一次报高值后，Agent 要求复测，第二次报高值才触发巡检。五种方案执行相同的任务。A 发送原始观测，B 发送特征，C 把上下文留在边缘并发送更新，D 在终端组装完整提示，E 全程在本地完成。A 至 D 通过两个本地 Python 进程交换消息，E 不启动边缘进程。

第二个命令把同一份五轮输入分别交给 A 至 E 和带缓存的普通 RPC。复制 [custom.py](examples/custom.py) 和 [workorder.json](examples/workorder.json) 到自己的目录，修改四个函数、输入与期望答案，再把两个文件路径传给命令。输出包含每轮的答案、请求次数及双向消息字节数。程序遇到答案不一致时会指出方法和轮次。只运行自己信任的 Python 适配器。输入会根据切分位置传给工作进程。

第三个命令根据给定条件估算整段会话耗时，列出候选方案和排除原因。换成 `profiles/compact.json` 会选 D，换成 `profiles/offline.json` 会选 E。`profiles/infeasible.json` 则应拒绝执行。示例中的计算开销、内存和链路是假设值。实际任务请先做独立标定。

## 怎么判断收益来自哪里

短输入中，会话管理可能比直接发送完整提示更贵。长前缀下，AFS-C 和缓存 RPC 都能复用历史。运行 `python examples/history_sweep.py` 可以查看两种情况。运行 `python examples/matched_rpc.py` 可以确认已知的两步任务在委托执行和普通复合 RPC 下都能用一次请求完成。

论文的仓储任务还需要在遇到障碍时重新规划。把路径修复放在终端后，两种有状态方法的远程调用均由 387 次减少到 144 次，均在 48 个场景中有 47 个能在一秒内完成。相同修复策略下，两者时延差的置信区间包含零。这个对照支持把可在本地完成的决策留在本地，不能据此声称 AFS 协议本身比普通 RPC 更快。

[切分接口和计量说明](PLACEMENT.md) · [论文复核索引](REPRODUCE.md) · [版本与授权状态](STATUS.md)

## 表 IV 的增益来自哪里

在同一上行份额下，增量上传让两个模型分别多交付了 26 和 29 个按时正确答案。其中 23 和 27 个原来就答对了，只是没有赶上截止时间。其余 3 和 2 个来自额外准入。准入规则相同，实际准入数会随负载改变。可以按模型、种子和任务编号查阅[逐条配对](deadlines/table-IV-pairs.csv)，也可先看[汇总](deadlines/table-IV-gains.csv)。

~~~sh
python deadline_evidence.py --out new-deadlines
~~~

输出目录须是新目录。该命令还会重建图 7(c) 中服务器推理含重载的平均耗时占比，并把表 VIII、X 中迟到的正确答案和提取错误分开。所用时钟和模型输出均来自原始记录。

## 表 VIII 和图 9 怎样对应

表中每行是一种负载。左边是两秒内答对的任务数，右边是背景用户各窗口 p95 往返时延的中位数。[主表](two-ue/table-VIII.csv) 与 [完整统计](two-ue/table-VIII-detail.csv) 使用完全相同的区组。预热后，三种策略均在两秒内给出全部回复，剩下的是答案错误。此时吞吐量持平，尾时延仍有差异。

图 9 从预热后的相同记录中提取短时变化、首次保护决策和回包延迟分布。图 (a) 的 100 ms 发送时间分箱，图 (b) 的在线滚动统计，表 VIII 的全窗口统计对应不同时间范围。图 (b) 的竖线表示两个时点的反馈 p95，旁边的 Wait 取控制器时钟上从首次触发到选择保护权重的时间。图 (c) 图例内的百分比表示 RTT 超过 100 ms 的回复占比。三条曲线均为已有观测，不能当作额外独立试验。

~~~sh
python table_viii.py --out new-table
python rebuild_figure9.py evidence/AFS-Research-0.5.0.zip new-fig --csv-only
~~~

图 5、7、9 的新版矢量图可以在有 NumPy 和 Matplotlib 的环境中用以下命令重建，每个输出目录均须是新目录。

~~~sh
python rebuild_figure5.py evidence/AFS-Research-0.5.0.zip figure5-output
python rebuild_figure7.py evidence/AFS-Research-0.5.0.zip figure7-output
python rebuild_figure9.py evidence/AFS-Research-0.5.0.zip figure9-output
~~~

图 5(a) 标注的是 180–260 个智能体区间的平均最终上行份额。图 7(b) 的虚线上方汇总三个试验，虚线下方为单次操作。图 7(c) 的柱高为平均总时长，柱内百分比为推理与其他工作各占的比例。
