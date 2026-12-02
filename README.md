# Five-in-a-row：两种 AI 策略与配对比赛

在有随机断线的 17 × 13 棋盘上比较两种五子棋 AI，提供人机对战、可视化 AI 对打和 20 局配对测试。

## 文件用途

| 文件 | 用途 |
| --- | --- |
| `project_chenmeihan.py` | 原 skeleton 版本，增加连续冲四、对手反击检查和残局搜索；本次仅改文件名，算法内容不变 |
| `project_uct.py` | 战术引导的 UCT/MCTS 版本，同时提供公共棋盘参数、绘图和胜负检查 |
| `project_battle.py` | 图形窗口中让 chenmeihan 与 UCT 自动对打 |
| `project_tournament.py` | 10 个棋盘各交换黑白打两局，统计胜率和实际思考时间 |
| `tournament_equal175.csv` | 已完成的历史 20 局逐局结果，可用 Excel 打开 |
| `tournament_equal175.json` | 同一轮历史测试的完整棋谱、配置、源码哈希和汇总统计 |

历史结果中的 `skeleton` 标签对应现在的 `project_chenmeihan.py`，结果文件保持原样。

## 安装运行环境

使用 Python 3.10–3.12。在 PowerShell 中进入本仓库目录后执行：

```powershell
py -3.12 -m venv .venv
& ".\.venv\Scripts\python.exe" -m pip install -r requirements.txt
```

下面的命令直接指定虚拟环境中的 Python，不需要激活环境。依赖为 NumPy 1.26.4 和 Pygame 2.6.1；AI 在 CPU 上计算，不需要 GPU。

## 人机对战

任选一个版本运行：

```powershell
& ".\.venv\Scripts\python.exe" ".\project_chenmeihan.py"
```

```powershell
& ".\.venv\Scripts\python.exe" ".\project_uct.py"
```

默认人执黑先走，鼠标左键落子；关闭窗口后重新执行命令即可重开。

## 可视化 AI 对打

```powershell
& ".\.venv\Scripts\python.exe" ".\project_battle.py"
```

默认 chenmeihan 执黑、UCT 执白。点击窗口取得键盘焦点后：

- `R`：使用下一个随机种子，换棋盘重开。
- `S`：保持当前棋盘布局，交换黑白重开。
- `Space`：暂停或继续。
- `Esc`：退出。

窗口底部显示双方名称、棋盘种子、步数和思考时间。图形对打保留策略文件的原始预算：chenmeihan 为 1.75 秒，UCT 为 0.60 秒。公平的相同预算比较请使用下面的批量程序。

## 20 局公平配对测试

```powershell
& ".\.venv\Scripts\python.exe" ".\project_tournament.py"
```

比赛安排：

- 棋盘种子为 5002–5011，共 10 种布局。
- 同一布局打两局，第一局策略 A 执黑，第二局策略 B 执黑。
- 每种策略各执黑 10 局、执白 10 局。
- 两种策略的总搜索预算统一为每步 1.75 秒，仅在内存中调整 `best_move` 的 `deadline`，不改策略源码。
- 两种 AI 顺序运行，避免并行比赛争抢 CPU。
- 每步模拟随机种子为 `棋盘种子 × 1000 + 步号`；相同种子和源码下，按时间截止的搜索仍可能因电脑负载不同而选出不同落点。
- 保存每步棋谱、实际思考时间、逐局胜负及总/分颜色胜率。

默认输出为 `tournament_chenmeihan_uct.json` 和同名 `.csv`。**直接运行会开始一轮新测试，不会复用已上传的历史 `tournament_equal175` 结果。**

只想每次跑一局时：

```powershell
& ".\.venv\Scripts\python.exe" ".\project_tournament.py" --max-games 1
```

`--max-games` 表示本次进程最多完成多少局，不改变整轮 20 局的安排。

### 暂停与续跑

在终端按 `Ctrl+C` 停止，再执行完全相同的命令即可从已保存的落子继续。正在计算但尚未保存的一步会重新计算；已完成的对局会跳过。

检查点采用临时文件加原子替换保存；恢复时优先读取最新的完整检查点。电脑合盖休眠会停止推进计算，是否能在唤醒后继续取决于终端进程是否仍在运行。

## 换策略文件重新比赛：改哪里？

**不用修改 `project_tournament.py`，只改命令里的两个策略文件路径和结果文件名。**

例如，将新策略保存为 `project_new.py`，与 UCT 比较：

```powershell
& ".\.venv\Scripts\python.exe" ".\project_tournament.py" --strategy-a ".\project_new.py" --strategy-b ".\project_uct.py" --output ".\tournament_new_vs_uct.json"
```

与 chenmeihan 比较：

```powershell
& ".\.venv\Scripts\python.exe" ".\project_tournament.py" --strategy-a ".\project_new.py" --strategy-b ".\project_chenmeihan.py" --output ".\tournament_new_vs_chenmeihan.json"
```

- `--strategy-a`、`--strategy-b`：选择参与比赛的两个 Python 文件；程序自动交换黑白，不需手动重排。
- `--output`：选择这一轮的 JSON 文件，同时生成同名 CSV。**换策略、改算法、或想重新完整测试时，用一个新的结果文件名。**
- 同一个策略组合完成 20 局后，重复原命令只会读取已完成的记录；要再测一轮，同样换 `--output`。
- 策略源码哈希或配置变化时，程序会拒绝继续使用旧结果，避免混合不同版本的成绩。
- 两个策略名称必须不同。统计标签来自文件名，去掉 `project_` 前缀。

### 新策略必须满足的接口

1. 定义 `best_move(state, color)`，返回整数 `(row, col)`，坐标从 0 开始。
2. `state` 为 `(board, edgeH, edgeV)`：棋盘用 `0` 表示空位，`+1` 表示黑棋，`-1` 表示白棋。
3. 只返回合法空位，不修改传入的棋盘或连线数组。
4. 在函数内用 `started = time.perf_counter()` 记录起点，并且只设置一次 `deadline = started + 数字常量`。批量程序会把该数字替换为 1.75。
5. 搜索循环必须实际检查 `deadline`；若还有独立的固定超时，也应控制在 1.75 秒之内。这个预算是策略主动检查的停止目标，不是外部强制杀进程的硬超时。
6. 文件中的图形游戏入口放在 `if __name__ == '__main__':` 下，避免导入策略时启动窗口。

最方便的做法是复制一个现有策略为新文件，只修改其中的 `best_move`。公共棋盘与裁判仍使用 `project_uct.py`，自定义策略不需要另外实现绘图或胜负检查。

## 游戏规则

- 黑棋先走。
- 横向、纵向的五连需要相邻连线存在；斜线方向始终连通。
- 连续同色棋子必须恰好为五个，六个或更多不计胜。
- 批量测试与 AI 对打中，满盘且没有五连时按 AI 原有规则计白胜。
- 两个人机脚本原来的满盘显示仍为平局；统计结果使用上一条的白胜规则。

## 已完成的历史 20 局结果

这轮采用上述 10 个种子和相同 1.75 秒预算，测试时 chenmeihan 文件仍名为 `project_skeleton.py`。

| 指标 | chenmeihan（历史标签 skeleton） | UCT |
| --- | ---: | ---: |
| 总胜率 | 60%（12/20） | 40%（8/20） |
| 执黑胜率 | 40%（4/10） | 20%（2/10） |
| 执白胜率 | 80%（8/10） | 60%（6/10） |
| 平均每步思考时间 | 1.481 秒 | 1.475 秒 |

其中 4 局为满盘判白胜。棋盘 5002、5003 上 chenmeihan 换边后都以五连获胜；5005 上也两胜，其中一局为满盘判胜；5004 上 UCT 换边后都以五连获胜。本轮 chenmeihan 略占优，扩大样本可以进一步确认这个差距。

两种策略都使用战术引导的 MCTS（蒙特卡洛树搜索），其中 UCT 用于选择搜索分支。chenmeihan 还加入专门的连续冲四、对手反击和残局搜索。模拟最多向后走六步，未到终局时使用局面评分。
