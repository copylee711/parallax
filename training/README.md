# 自训立场小模型：队友上手指南

这份指南写给**没训练过模型的队友**。照着做，不需要先懂深度学习。每一步都写了：谁来做、在哪做、敲什么命令、做完应该看到什么、出错了怎么办。

遇到指南里没写的问题，把报错的**完整文字**（不要只截一半）发到群里。

---

## 0. 我们在做什么，为什么要做

Parallax 要判断"某个知乎回答对某条命题是**支持**、**反对**，还是**没涉及**"。现在这件事交给两个线上"判官"模型，两个都同意才算数。优先用两个免费决策模型 Jev 和 pplx；Jev 不可用时由大模型 DeepSeek 顶上。它们有三个问题：慢、有调用上限（实测 Jev 免费档用了约 250 次就停止服务）、哪天下线了我们就瘫了。

所以我们要训练一个**自己的小模型**：
- **老师**：两个判官意见一致、而且都很有把握的那些判断，当作标准答案。
- **学生**：一个几亿参数的中文小模型，学着做同样的三选一。
- **用法**：学好以后放在服务器 CPU 上跑。它有把握的直接用，没把握的再交给判官。这样又快又省调用。

这个做法叫**监督蒸馏**（让小模型模仿大模型的判断）。对外就这么说，不要说成"强化学习"。

**什么算成功**：在我们**人工标注**的 200 条样本上，小模型的宏 F1（第 3 节解释）不低于"两判官合议"的 90%。达不到也没关系，如实写进计划书，小模型只作离线兜底。

---

## 1. 分工与时间线

| 日期 | 事情 | 谁 | 本文对应章节 |
|---|---|---|---|
| 11.17 起 | 服务器每天两次分析热榜议题，自动攒数据 | 自动 | — |
| 11.20 | 从 10 个样例议题里抽 200 条做标注集 | 队长 | §5 |
| 11.20–11.26 | 两人独立标注，第三人裁定分歧 | 标注员 ×3 | §6 |
| 11.26 | 用标注集评测两个判官 | 训练负责人 | §9 |
| 11.29 | 导出训练集、切分 | 队长 + 训练负责人 | §4、§7 |
| 11.29–11.30 | 在 Kaggle 上训练两个候选模型，选一个 | 训练负责人 | §8 |
| 12.01 | 在标注集上评测，对比判官 | 训练负责人 | §9 |
| 12.02 | 交付模型，队长接入服务器 | 训练负责人 → 队长 | §10 |

**训练负责人在 11.29 之前就可以先把流程练一遍**：用队长先导出的一小份数据，在 Kaggle 上跑通 §8 的"冒烟测试"。等正式数据到了，只是把文件换一下。

---

## 2. 开始前准备（每人 15 分钟）

### 训练负责人
1. **GitHub**：接受仓库 `copylee711/parallax` 的协作邀请（找队长要）。
2. **Kaggle 账号**：去 <https://www.kaggle.com> 注册。然后在 Settings → Phone Verification 里**验证手机号**，不验证就用不了 GPU。Kaggle 每周大约有 30 小时免费 GPU，够用。
3. **本机 Python 3.10 及以上**（只用来跑几个小脚本，不需要显卡）。命令行输入 `python --version` 检查。Windows 没装的话去 <https://www.python.org/downloads/> 安装，安装时勾选 "Add python.exe to PATH"。
4. **把代码拉到本机**：
   ```bash
   git clone https://github.com/copylee711/parallax.git
   cd parallax
   ```
   不会用 git 的话，在 GitHub 仓库页面点绿色 Code 按钮 → Download ZIP，解压也行。

### 标注员
只需要 Excel 或 WPS，以及从队长那里拿到的一个 CSV 文件。直接跳到 §6。

---

## 3. 名词速查

| 词 | 意思 |
|---|---|
| 议题 | 用户输入的问题，比如"大学毕业应该考研还是直接工作"。每个议题有一个 `topic_id`，形如 `t_2b5fc26388` |
| 命题 | 从回答里归纳出的一句可以赞同或反对的话，比如"读研能提升就业起点" |
| 格子 | 一个（回答，命题）组合。每个议题大约 80 个回答 × 16 条命题 ≈ 1300 个格子 |
| 三个标签 | `support` 支持、`oppose` 反对、`none` 未涉及 |
| 判官 | 线上模型，各自给出标签和置信度（0–1）。优先用两个免费决策模型 Jev 和 pplx；Jev 免费档不可用时（实测经常如此）由大模型 DeepSeek 顶上，记作 `llm`。每个格子只用两个判官 |
| 合议 | 两个判官的结果按规则合并。意见不一致时记为 `uncertain`，线上不展示 |
| 训练样本 | 两个判官**标签相同且置信度都 ≥ 0.8**的格子 |
| 标注集 | 人工标的 200 条，是**唯一的"考卷"**，绝不能拿来训练 |
| 宏 F1 | 三个标签各算一个 F1（兼顾查准和查全的 0–1 分数），再取平均。"未涉及"特别多，只看准确率会被它骗，所以看宏 F1 |
| 按议题切分 | 同一个议题的数据要么全进训练，要么全不进。否则模型会"见过考题"，分数虚高 |
| 温度校准 | 训练完调一个数，让模型说"90% 把握"时真的大约九成对。接入服务器时要用 |

---

## 4. 拿到数据（队长做）

数据在服务器 `xa` 的数据库里，只有队长能登录。**数据里有知乎回答的原文摘要**，只能在队内传，放在私有位置：
- 不要提交到 git（`training/data/` 已经被 git 忽略）；
- 不要传到公开网盘，或设为公开的 Kaggle 数据集。

```bash
# 1) 训练样本（两判官一致且高置信）
ssh xa 'docker exec parallax-app-1 sh -c "cd /app/backend && .venv/bin/python -m app.cli export-training --out /data/export/stance.jsonl"'
# 2) 样例议题的全部格子（抽标注集用；--topics 后面换成 10 个样例议题的 topic_id，逗号分隔）
ssh xa 'docker exec parallax-app-1 sh -c "cd /app/backend && .venv/bin/python -m app.cli export-training --all-cells --topics t_xxx,t_yyy --out /data/export/cells.jsonl"'
# 3) 拷到本机
scp xa:/opt/parallax/data/export/stance.jsonl xa:/opt/parallax/data/export/cells.jsonl training/data/
```

第 1 条命令会打印三类各有多少条，例如 `{'support': 5210, 'oppose': 1830, 'none': 9400}`。

**样例议题的 topic_id 去哪找**：列出服务器上全部议题，第一列就是 topic_id：
```bash
ssh xa 'docker exec parallax-app-1 sh -c "cd /app/backend && .venv/bin/python -m app.cli topics"'
```
网站结果页做好以后，浏览器地址栏 `/t/` 后面那串也是。第四列是题型（下面"题型"一段）。

**题型（2026-11-15 起）**：作品开始按题型用不同方式呈现（争鸣 debate、口碑 review、攻略 guide、推荐 pick、解惑 explain、成因 cause、经历 experience，见规格 06）。对训练来说**任务不变**，还是"一条陈述 + 一段回答 → 支持 / 反对 / 未涉及"，输入格式也不变；只是陈述的说法会更多样（"《X》的剧本出色""新手应先学基础语法""推荐某款耳机"）。所以：
- 导出的每行多了 `lens` 字段，训练脚本忽略它，混在一起训就行；
- 抽标注集用的议题请**按题型分散着挑**（每个题型 1–2 个，至少覆盖 debate、review、guide、pick、explain、cause），这样评测能分题型报分，证明小模型在各类题上都能用；
- `prepare.py` 会打印各题型的样本数和议题数；`evaluate.py` 在标注集含多个题型时多报一段 `by_lens`。

两个文件长这样（每行一个 JSON）：
```
stance.jsonl: {"topic_id": "t_…", "lens": "guide", "question": "…", "answer_id": "…", "text": "回答摘要", "proposition": "命题", "label": "support"}
cells.jsonl : 上面这些字段，再加 consensus（合议结果）、judges（两个判官各自的判断）、bucket（见 §5）
```

---

## 5. 抽标注集（队长或训练负责人，5 分钟）

```bash
cd parallax
python training/sample_annotation.py training/data/cells.jsonl --n 200
```

输出三个文件，都在 `training/data/` 下：

| 文件 | 给谁 | 内容 |
|---|---|---|
| `annotation.csv` | 标注员 | 200 行待标注，**不含任何模型的判断** |
| `annotation_key.jsonl` | 只给训练负责人 | 这 200 条上两个判官各自怎么判的，评测时用。**不要给标注员看** |
| `holdout_topics.txt` | 训练负责人 | 这些议题之后要从训练集里整体排除 |

抽样规则（议题请按题型分散着挑，见 §4"题型"）：按"判官一致且高置信 / 一致但低置信 / 不一致"三类，各抽约三分之一。每类里再按标签轮流取，避免 200 条几乎全是"未涉及"。如果屏幕上提示"某类只有 N 条，不够"，说明样例议题的数据不够，告诉队长。

---

## 6. 人工标注（标注员）

### 6.1 打开文件
- **WPS / Excel**：直接双击 `annotation.csv`。如果中文是乱码：Excel 里点"数据 → 从文本/CSV"，编码选 "65001: Unicode (UTF-8)"。
- 每人**另存一份自己的副本**，文件名加上名字，比如 `annotation_张三.csv`，保存时格式选 **CSV UTF-8**。

### 6.2 每一列

| 列 | 说明 |
|---|---|
| id | 不要改 |
| question | 议题 |
| proposition | 命题（要判断的那句话） |
| text | 回答摘要（只看这个，**不要去知乎查原文**） |
| annotator_a | 标注员 A 填：`支持` / `反对` / `未涉及` |
| annotator_b | 标注员 B 填，同上 |
| adjudicated | 两人不一致时，第三人填最终答案；一致的行留空 |
| note | 拿不准时写一句理由 |

两位标注员**各填各的列，不看对方，也不看任何模型的输出**。全部填完后交给第三人合并，只在两人不一致的行上裁定。

### 6.3 怎么判（04 §5.2）

**只判回答对"命题"这一句话的态度，不判它对"议题"的态度。** question 列只是背景，告诉你这段话是在哪场讨论里写的。命题是从这场讨论的众多回答里归纳出的一个具体说法，每个议题有十几条，分别覆盖不同角度。一个回答对议题的总体立场（比如"支持留在大城市"）和它对某条命题的态度是两回事：主张留在大城市的人，完全可能同意"大城市难有归属感"，只是觉得不重要；也可能根本没谈归属感，那就是未涉及。

- **支持**：作者明确赞同这条命题，或者他的论述得出的结论和命题一致。
- **反对**：作者明确否定这条命题，或者他的论述得出的结论和命题相反。
- **未涉及**：回答没有就这条命题表态。**提到了相关话题但没表明立场，也算未涉及。**
- 讽刺、反话按作者的**真实意思**判。
- 拿不准就标**未涉及**，并在 note 里写原因。

**例子**（命题：读研能提升就业起点）

| 回答摘要 | 标签 | 为什么 |
|---|---|---|
| "我同学读完研直接进了大厂，本科生连简历都过不了" | 支持 | 论述的结论与命题一致 |
| "读研出来起薪跟工作三年的本科生差不多，白白耽误三年" | 反对 | 结论与命题相反 |
| "考研真的很累，我每天学十二个小时" | 未涉及 | 说的是考研辛苦，没对"就业起点"表态 |
| "呵呵，读个研就能逆天改命了是吧" | 反对 | 反话，真实意思是否定 |
| "读不读研要看专业" | 未涉及 | 没有表明立场（除非后面明确说某些专业读研确实提升起点） |

每条大约 30 秒，200 条约 2 小时。中间休息一下，疲劳时最容易标错。

### 6.4 交回
把合并好的一份 `annotation.csv`（三列都填好）交给训练负责人，放回 `training/data/annotation.csv`。

---

## 7. 切分训练集（训练负责人，本机，1 分钟）

```bash
python training/prepare.py training/data/stance.jsonl --holdout training/data/holdout_topics.txt
```

应该看到类似：
```
议题 52 个（验证 5 个，排除标注集 10 个）
train 21034 {'support': 6120, 'oppose': 2201, 'none': 12713}
val   2290 {'support': 650, 'oppose': 250, 'none': 1390}
```
- 会生成 `training/data/train.jsonl` 和 `val.jsonl`。
- 标注集的议题被整体排除；剩下的议题再随机抽 10% 做验证集，用来在训练中挑最好的一轮。
- 以后有新导出的数据，把几个文件都列上就行（会自动去重）：`python training/prepare.py 旧.jsonl 新.jsonl --holdout ...`
- 如果 `val` 是 0：说明议题太少（只有 1 个）。等数据多了再切，或者冒烟测试时用 `--val training/data/train.jsonl` 凑合。

---

## 8. 在 Kaggle 上训练（训练负责人）

### 8.1 上传数据和代码（每次数据更新做一次）
1. 本机新建一个文件夹（例如 `kaggle_upload`），放进这些文件：
   - `training/` 下的 `common.py`、`train.py`、`predict.py`、`requirements.txt`
   - `training/data/` 下的 `train.jsonl`、`val.jsonl`、`annotation.csv`（训 v2 时再加 `train_v2.jsonl`、`val_v2.jsonl`、`debate5_eval.jsonl`，见 8.5.1）
2. Kaggle 网页左侧 **Datasets → New Dataset**，把文件夹里的文件全部拖进去，标题写 `parallax-stance`。**Visibility 一定选 Private。** 点 Create。
3. 数据更新时，打开这个数据集 → **New Version** 重新上传即可。

### 8.2 新建 Notebook
1. 左侧 **Code → New Notebook**。
2. 右侧面板 **Session options**（有的界面叫 Settings）里：
   - **Accelerator** 选 **GPU T4 x2**（选不了就是手机号没验证）；
   - **Internet** 打开（要下载底座模型）。
3. 右侧 **Input → Add Input**，搜你刚建的 `parallax-stance` 加进来。它挂在 `/kaggle/input/` 下面，但具体几层目录因账号和 Kaggle 版本而不同（新版常见 `/kaggle/input/datasets/<用户名>/parallax-stance/`），所以下面的代码自己去找，不写死路径。

### 8.3 第一个代码格：准备环境
```python
import glob, os, shutil
# 在 /kaggle/input 下面不管几层都找：.py 和 requirements.txt 放到工作目录，.jsonl / .csv 放到 data/
os.makedirs('/kaggle/working/data', exist_ok=True)
for f in glob.glob('/kaggle/input/**/*', recursive=True):
    name = os.path.basename(f)
    if name.endswith('.py') or name == 'requirements.txt':
        shutil.copy(f, '/kaggle/working/')
    elif name.endswith(('.jsonl', '.csv')):
        shutil.copy(f, '/kaggle/working/data/')
print(sorted(os.listdir('/kaggle/working')), sorted(os.listdir('/kaggle/working/data')))
%cd /kaggle/working
!pip install -q -r requirements.txt
!nvidia-smi
```
点格子左边的运行按钮。第一行打印应该列出 `train.py`、`predict.py`、`common.py`、`requirements.txt` 和 `train.jsonl`、`val.jsonl`、`annotation.csv`；**列表是空的**说明数据集没加进来（回到第 3 步），或者文件被压成了 zip（上传时直接拖文件，不要拖压缩包）。最后应该看到两张 Tesla T4 的信息。pip 打印的 "dependency conflicts" 警告列的是 Kaggle 预装的其他包，可以不管。

**不要给 pip 加 `-U`**，也不要自己装 torch。Kaggle 预装的 torch 和 torchvision 是配套的，单独升级 torch 后，transformers 一导入就报 `operator torchvision::nms does not exist`。如果已经这样装坏了，点 **Run → Factory reset**（或 Restart & clear cell outputs 后重开会话）恢复预装环境，再按上面的命令重来。

### 8.4 第二个代码格：冒烟测试（先用 200 条跑 1 轮，确认不报错，约 3 分钟）
```python
!python train.py --base BAAI/bge-reranker-v2-m3 --out runs/smoke --limit 200 --epochs 1 --batch 8 --max-length 256
```
最后打印出一段 JSON（含 `"temperature"` 和 `"val"`）就说明通了。出现 `MISMATCH ... Reinit due to size mismatch` 的提示是**正常的**：底座原本输出 1 个数，我们换成了 3 个类别的输出层。

### 8.5 正式训练：两个候选底座各跑一次

| 底座 | 大小 | 命令 | T4 上大约 |
|---|---|---|---|
| `BAAI/bge-reranker-v2-m3` | 0.6B，中文强 | `!python train.py --base BAAI/bge-reranker-v2-m3 --out runs/bge-v1 --batch 4 --grad-accum 2` | 1.7 万条 × 3 轮：3–4 小时 |
| `jhu-clsp/mmBERT-base` | 0.3B，更快 | `!python train.py --base jhu-clsp/mmBERT-base --out runs/mmbert-v1 --batch 8 --grad-accum 1` | 1.5–2 小时 |

- `--batch` 是**每张卡**的条数：双卡 T4 时实际一步是 batch × 2 × grad-accum = 16 条。默认开着梯度检查点省显存。【实测】bge 用 `--batch 8`、长度 512 第一步就显存不够（`OutOfMemoryError`）。
- **`!python` 格子报错不会让 Notebook 失败**，页面照样显示 "Successfully ran"。几分钟就"跑完"了，一定去 Logs 里搜 `Traceback` / `Error`。
- 训练日志每 50 步打印一次 `loss`，总体应该往下走。每一轮结束会打印 `eval_macro_f1`。
- **长时间训练别开着网页干等**：点右上角 **Save Version → Save & Run All (Commit)**，Kaggle 会在后台跑完，最长 12 小时，关掉浏览器也行。跑完在这个 Notebook 的 **Output** 里能看到 `runs/` 文件夹。
- 两个底座选 `eval_macro_f1` 高的那个；差不多时选 mmBERT（更快，更适合服务器 CPU）。

> **Save Version 只会跑 Notebook 里现有的格子。** 只放了 8.3 那一格就提交，会在一两分钟内"跑完"，Output 里只有复制过去的代码和数据，没有权重。提交前 Notebook 里应该依次是：8.3 准备环境 → 8.5 正式训练 → 8.6 预测（以及 8.7 的 zip）。8.4 冒烟测试在编辑页手动跑通后删掉或注释掉。

### 8.5.1 v2：用反向命题补"反对"样本

【实测】bge-v1 验证集 macro F1 0.654：支持 0.83、未涉及 0.96，反对只有 0.17。在标注集里双判官都高置信判为"反对"的 20 条上，v1 只判对 4 条，11 条判成了"支持"。原因是训练集里反对只占 3.5%（608 条），而 bge-reranker 底座原本是做相关性排序的，学成了"相关就是支持"。

v2 不加新标注，用逻辑推出新样本（本机做，几分钟）：

```bash
cd backend && uv run python -m app.cli negate-props ../training/data/train.jsonl ../training/data/val.jsonl   # 大模型给每条命题写反向命题 → training/data/negations.jsonl
python training/augment.py                                                                                  # → train_v2.jsonl、val_v2.jsonl
```

- 回答支持 P → 反对 ¬P（合成反对）；回答未涉及 P → 未涉及 ¬P（合成同样多的未涉及，免得模型学成"有'不'字就是反对"）。
- 回答反对 P **不**推成支持 ¬P：大模型写的 ¬P 有时是反面而不是严格否定（"更有利"→"更不利"），这一步推理不成立。
- 【实测】593 条命题写出 591 条反向；训练集 25997 条（反对 4970，其中合成 4362），验证集 2359 条（反对 339，其中合成 329）。
- 合成行带 `"synthetic": "negation"`。`calibration.json` 里的 `val` 是含合成样本的指标（用来挑最好的一轮），`val_real` 只算真实样本，和 v1 直接可比。

Kaggle 上把数据集 New Version 加进两个新文件，8.5 的命令换成：

```python
!python train.py --base BAAI/bge-reranker-v2-m3 --out runs/bge-v2 --train data/train_v2.jsonl --val data/val_v2.jsonl --batch 4 --grad-accum 2
!python predict.py runs/bge-v2 data/debate5_eval.jsonl --out runs/bge-v2/debate5_pred.jsonl   # 独立评测集，下载后在本机算分
```

样本多了约 75%，T4 ×2 上大约 6–7 小时（Kaggle 单次上限 12 小时）。

真实反对（2026-11-15 补）：服务器上新跑 10 个对立鲜明的争鸣题，取双判官高置信一致的格子，按议题对半分：
- 5 题并进 `train.jsonl`（`debate5_train.jsonl`，2522 条，反对 215），其命题也写了反向命题、参与增广；
- 5 题留作独立评测集 `debate5_eval.jsonl`（2767 条，反对 154），不进训练也不进验证。

【实测】重新增广后 `train_v2.jsonl` 30551 条（真实反对 823、合成反对 5378），`val_v2.jsonl` 不变。v1 在 `debate5_eval` 上：macro F1 0.785，支持 0.84、未涉及 0.92、反对 0.60（召回 0.50）。v2 训完在本机跑 `python training/predict.py <模型目录> training/data/debate5_eval.jsonl --out ...` 对比。8.6 里的 `runs/bge-v1` 相应改成 `runs/bge-v2`。

### 8.5.2 v3：只用真实数据，扩到 123 个议题（2026-11-16）

v2 在 `debate5_eval` 上反而变差（macro F1 0.741、反对 0.48，精确率 0.41，合成反对让模型过度判"反对"），不采用。v3 不做合成，改用更多真实议题：服务器又跑了 70 个对立鲜明的争鸣题，连同之前的议题全量导出。

```bash
ssh xa 'docker exec parallax-app-1 sh -c "cd /app/backend && .venv/bin/python -m app.cli export-training --out /data/export/stance_v3.jsonl"'
scp xa:/opt/parallax/data/export/stance_v3.jsonl training/data/
# holdout_v3.txt = holdout_topics.txt（标注集 10 题）+ debate5_eval 的 5 题
python training/prepare.py training/data/stance_v3.jsonl --holdout training/data/holdout_v3.txt --suffix _v3 --max-none 14000
```

- 【实测】导出 70600 条（支持 21585、反对 3672、未涉及 45343）。留出 15 题后 123 题，验证 12 题。
- 训练集全量 57058 条，3 轮会超过 Kaggle 单次 12 小时，所以 `--max-none 14000` 把训练集里的"未涉及"随机降到 1.4 万条；验证集不动，保持真实分布。最终 train_v3 34874 条（支持 17710、反对 3164、未涉及 14000），val_v3 6591 条（反对 262）。
- 已核对 `debate5_eval` 和标注集的议题都不在 train_v3 / val_v3 里。
- 数据集新版本只放 v3 需要的文件（代码、annotation.csv、debate5_eval.jsonl、train_v3、val_v3）；Notebook 里 `bge-v2` 全换成 `bge-v3`，用 CLI 提交：`kaggle kernels push -p <目录> --accelerator NvidiaTeslaT4`。

【实测】v3 结果（2026-11-17，Kaggle T4 ×2，3 轮）：

| 模型 | debate5_eval macro F1 | 反对 P / R / F1 | 支持 F1 | 未涉及 F1 |
|---|---|---|---|---|
| v1 | 0.785 | — / 0.50 / 0.60 | 0.84 | 0.92 |
| v2（合成反对） | 0.741 | 0.41 / — / 0.48 | — | — |
| **v3** | **0.822** | 0.67 / 0.70 / 0.686 | 0.851 | 0.929 |
| v3 + 先验校正 | 0.831 | 0.72 / 0.68 / 0.696 | — | 0.937 |

- 验证集（12 个真实分布议题）macro F1 0.766，反对 F1 0.53；温度 2.55。
- 154 条真实反对里 108 条判对，28 条判成支持（v1 是一半判错）。
- **先验校正**：训练集把"未涉及"降到 1.4 万条，模型因此少判"未涉及"。推理时把每类概率乘以（真实占比 / 训练集占比）再取最大，真实占比用验证集分布（支持 29%、反对 4%、未涉及 67%）。在 debate5_eval 上试了 0、0.5、1 三档校正强度，1（完全校正，也是理论上的标准做法）最好；因为是在评测集上比较选出的，报告时如实说明。
- 标注集（200 条，6 种题型，还没有人工金标）只能和两个判官的合议比：高置信一致的 67 条里 v1 一致 0.72、v3 0.67（校正后 0.69），其中"反对"v1 4/20、v3 7/20，"未涉及"v1 22/24、v3 17/24。每类只有二十来条，差别在噪声范围内；等人工金标出来再下结论。
- 结论：v3 作为当前最好的版本（争鸣题上明显好于 v1），接入时带上先验校正。

### 8.6 在标注集上预测
```python
import os
# 训练没产出模型就在这里报错停下，Notebook 会显示失败，而不是"Successfully ran"
assert os.path.exists('runs/bge-v1/calibration.json'), '训练没有完成，去 Logs 里搜 Traceback'
!python predict.py runs/bge-v1 data/annotation.csv --out runs/bge-v1/annotation_pred.jsonl
!python predict.py runs/bge-v1 data/annotation.csv --device cpu --batch 1   # 测 CPU 单条耗时，写进报告
```
第二条会打印"平均每条 xx 毫秒（cpu）"。服务器是 CPU，这个数决定小模型能不能真的提速。

### 8.7 下载结果
在 Notebook 的 **Output** 里找到 `runs/bge-v1/`，下载整个文件夹（太大的话先在代码格里 `!cd runs && zip -r bge-v1.zip bge-v1` 再下载 zip）。文件夹里应该有：
`config.json`、`model.safetensors`、`tokenizer*` 若干个、`calibration.json`、`annotation_pred.jsonl`。

### 8.8 用 Colab 也行
Colab（<https://colab.research.google.com>）：菜单 **代码执行程序 → 更改运行时类型 → T4 GPU**。把 8.1 那个文件夹传到 Google Drive，挂载后 `%cd` 进去，命令和上面一样，只是路径不同。注意 Colab 免费版可能中途断开，长时间训练优先用 Kaggle。

### 8.9 导出 ONNX、上传 Hugging Face、接入线上（2026-11-17，v3）

```bash
# 1) 只下权重相关文件（约 2.1GB）
kaggle kernels output copy101/parallax -p training/outputs/bge-v3-weights --file-pattern 'runs/bge-v3/'
# 2) 导出 ONNX + int8 量化，并在 debate5_eval 前 200 条上对比 PyTorch 与 ONNX
training/.venv/Scripts/python training/export_onnx.py training/outputs/bge-v3-weights/runs/bge-v3     --out training/outputs/stance-v3-onnx --check training/data/debate5_eval.jsonl
# 3) 上传 Hugging Face（私有库，12.05 作品公开时一起公开）：根目录放 PyTorch 权重，onnx/ 放量化模型
# 4) 拷到服务器，在 /opt/parallax/.env 里加 PARALLAX_STANCE_MODEL=/data/models/stance-v3，重建容器
scp training/outputs/stance-v3-onnx/{model.int8.onnx,tokenizer.json,calibration.json} xa:/opt/parallax/data/models/stance-v3/
```

- 导出需要训练环境里装 `onnx onnxruntime onnxscript`（只在本机用）。服务器只装 `onnxruntime` 和 `tokenizers`，不装 PyTorch。
- 线上用法见规格 02 §D0：只接走先验校正后 `P(none) ≥ 0.97` 的格子，支持、反对仍交判官。`/api/status` 的 `stance_model` 显示是否加载成功。
- 实际接走比例看 `call_log` 里 `service='stance_model'` 的 `status`（"接走 k/n"）。

**v3 实测结果（2026-11-17）**：
- 量化 ONNX 与 PyTorch 在 debate5_eval 前 200 条上预测一致 98.0%（196/200）；量化模型 570MB。本机 CPU 单条约 356 毫秒。
- 服务器（xa，Xeon 8173M 2.0GHz，无 VNNI）容器内：单条 512 token 约 2.6–3.2 秒，256 token 约 1 秒，加载约 15 秒。一个议题约 1000 个格子要 17–40 分钟。
- 结论：线上不启用（第 4 步不做），理由见规格 02 §D0。模型已传到私有库 `Copy101/parallax-stance-v3`，服务器 `/opt/parallax/data/models/stance-v3` 也留着一份，以后换机器只需设环境变量。
- 注意：fp32 ONNX 超过 2GB 时权重会拆成几百个外部文件，脚本量化完会删掉，只留三个文件。数据文件按 `\n` 分行，不要用 `splitlines()`（回答里有 U+2028）。

---

## 9. 评测（训练负责人，本机，1 分钟）

把 `annotation_pred.jsonl` 放到本机任意位置，然后：

```bash
python training/evaluate.py training/data/annotation.csv training/data/annotation_key.jsonl --pred 路径/annotation_pred.jsonl
```

只评判官（标注刚完成时）就去掉 `--pred` 那部分。

**看这几项**：
- `annotators.raw_agreement` 和 `kappa`：两位标注员的一致程度。kappa 大于 0.6 算不错，**这个数要写进计划书**。
- `systems.<判官名> / consensus / small_model.macro_f1`：各自的宏 F1。判官名有 jev、pplx、llm，以数据里实际出现的为准。
- `judge_coverage`：每个判官判了标注集里的多少条。Jev 停用期间的格子没有 jev 的判断，它的 F1 会被拉低，看分数时对照这一项。
- `consensus_coverage`：合议给出明确结论（不是 uncertain）的比例。
- `passes_bar`：小模型是否达标（≥ 合议宏 F1 × 0.9）。

把整段输出存成 `eval_report.json`，和模型一起交。

---

## 10. 交付给队长

交这些：
1. 模型文件夹（zip），放队内网盘或私有的 Hugging Face 仓库。**不要提交到 git**，文件太大。
2. `eval_report.json`。
3. 下面这张实验记录表（复制到群里或 `training/EXPERIMENTS.md`，这个文件可以提交）：

| 日期 | 底座 | 训练条数 | 轮数 | batch / 累积 | 验证宏 F1 | 标注集宏 F1 | 合议宏 F1 | 达标 | CPU 毫秒/条 | 备注 |
|---|---|---|---|---|---|---|---|---|---|---|
| 11.30 | bge-reranker-v2-m3 | 21034 | 3 | 8 / 2 | 0.81 | 0.78 | 0.83 | 是 | 180 | 示例 |

队长负责接入服务器：小模型先判，它的（校准后）置信度高于阈值就直接用，否则交给判官。

---

## 11. 常见问题

| 现象 | 原因与解决 |
|---|---|
| `CUDA out of memory` | 显存不够。把 `--batch` 减半，同时 `--grad-accum` 加倍（效果等价）；还不行就加 `--max-length 384` |
| Kaggle 里 Accelerator 选不了 GPU | 手机号没验证，或本周 GPU 额度用完（右上角头像 → Settings 能看到剩余额度） |
| 下载底座模型很慢或失败（本机） | 国内访问 Hugging Face 不稳。命令前加镜像：Linux/Mac 用 `export HF_ENDPOINT=https://hf-mirror.com`，Windows PowerShell 用 `$env:HF_ENDPOINT="https://hf-mirror.com"`。Kaggle 和 Colab 在海外，不需要 |
| `RuntimeError: operator torchvision::nms does not exist`，随后 `Could not import module 'Trainer'` | pip 升级了 torch，和预装的 torchvision 不配套。Factory reset 后用不带 `-U` 的安装命令（8.3） |
| `FileNotFoundError: .../train.jsonl` | 路径不对。在代码格里 `!ls /kaggle/working/data` 看看文件在不在 |
| 打开 CSV 中文乱码 | 见 §6.1 |
| 宏 F1 很低，但准确率很高 | 模型偷懒全猜"未涉及"。检查训练集里 support / oppose 是不是太少；可以多训一轮，或者等数据多一点 |
| 验证宏 F1 一直不涨，loss 不降 | 学习率可能不合适。试试 `--lr 1e-5` 或 `--lr 3e-5`，一次只改一个参数，并记进实验表 |
| 训练到一半 Kaggle 断开 | 用 8.5 说的 Save & Run All (Commit) 在后台跑 |
| 想先在本机试（无显卡） | 可以，但只能用极小模型验证流程：`--base hf-internal-testing/tiny-random-BertForSequenceClassification --limit 64 --epochs 1`。这个模型是随机权重，分数没有意义 |

---

## 12. 千万别做

1. **别用标注集的议题训练。** `prepare.py --holdout` 已经帮你排除了，别绕过它。
2. **别按格子随机切分**，要按议题切。`prepare.py` 已经这样做了。
3. **标注员别看模型或判官的输出**，否则标注集就不是"独立的考卷"了。
4. **别改 `common.py` 里的 `LABELS` 顺序**。服务器按这个顺序读模型输出。
5. **别把任何数据文件传到公开的地方**（公开 Kaggle 数据集、公开网盘、git）。里面有知乎原文。
6. 别把"蒸馏"说成"强化学习"。

---

## 附：文件清单

| 文件 | 作用 | 依赖 |
|---|---|---|
| `common.py` | 标签顺序、输入格式、宏 F1、Kappa | 标准库 |
| `sample_annotation.py` | 分层抽标注集 | 标准库 |
| `prepare.py` | 按议题切分训练 / 验证集，排除标注集议题 | 标准库 |
| `augment.py` | v2 增广：按反向命题合成反对 / 未涉及样本（8.5.1） | 标准库 |
| `train.py` | 微调 + 温度校准，输出模型与 `calibration.json` | torch、transformers |
| `predict.py` | 批量预测，测 CPU 耗时 | torch、transformers |
| `evaluate.py` | 标注员一致率、判官与小模型的宏 F1、是否达标 | 标准库 |
| `requirements.txt` | 训练环境依赖 | — |

后端导出命令在 `backend/app/cli.py` 的 `export-training`（反向命题是 `negate-props`），导出逻辑在 `backend/app/training_export.py`。整个流程已在本机用极小模型从导出到评测跑通过一遍（2026-11-14）。
