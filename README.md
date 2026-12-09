# 御苑闲庭 · GPT Music Lab

一个以 GPT 为创作者、以 MIDI Markdown（MMD）为音乐源文件、以 Python/GitHub Actions 为编译与渲染环境的音乐实验仓库。

第一首作品：**《御苑闲庭》**。它描绘一位帝王暂离政务，在宫苑后花园散步、临水小坐的片刻。作品采用 48 小节的引子—主题 A—主题 B—发展—再现—尾声结构，以 D 宫五声音阶（D、E、F#、A、B）作为全曲有音高声部的统一音高材料，而非只约束主旋律。和声使用开放五声组合、空五度以及二度/四度叠置；原声钢琴、大提琴、小提琴、弦乐合奏、Warm Synth Pad 和电钢琴通过音区分工、疏密变化与空间织体呈现现代园林意境。作品不以民族乐器音色作为中国题材的身份标签，也不是对某一历史朝代宫廷乐制的复原。

## 创作与构建流程

```text
compositions/*.mmd
       │
       ▼
Python MMD track-aware compiler adapter
       │
       ▼
build/*.mid
       │
       ▼
FluidSynth + FluidR3 GM SoundFont
       │
       ▼
build/*.wav
       │
       ▼
FFmpeg (lossless FLAC)
       │
       ├─────────────────────────────────────┐
       ▼                                     ▼
scripts/analyze_audio.py              scripts/music_review.py
       │                               默认：GitHub Actions CPU
       ├── FFT/STFT 2048 / 4096 / 16384  4 threads / MOSS-Music
       ├── Chromagram                   │
       └── RMS dynamics                 └── 可选 Kaggle T4 ×2
       │                                    （单张 CUDA 设备）
       ▼                                     │
build/*.png + FFT JSON                      ▼
                                  build/music_review.md / .json
       │                                     │
       └───────────────┬─────────────────────┘
                       ▼
               独立分析 / 评审 Artifacts
```

- **唯一权威源文件：** `.mmd`。GPT 应修改音乐源文件，不应手工修改 MIDI 或 FLAC 构建产物。
- **MIDI 编译：** 使用锁定版本的 MIDI Markdown 解析器与事件展开器，由仓库内的 Python 适配器逐轨写入标准 MIDI。上游 CLI 的多轨编译/统计路径存在 `Track` AST 类型错误，因此不直接调用其 `compile` 子命令。
- **音频渲染：** FluidSynth 使用 General MIDI SoundFont 离线渲染。
- **五声约束：** 大提琴、小提琴、钢琴、弦乐、合成器等全部有音高声部的音符严格使用 D、E、F#、A、B；构建脚本逐轨检查全部 MIDI 音符，任何越界音符都会使该项验收失败。
- **最终音频：** 先测量 WAV 的 EBU R128 综合响度与真峰值，再用恒定增益校准到 -18 LUFS / -1 dBTP 上限，不使用动态压缩；最终为 44.1 kHz / 16-bit FLAC。通过 GitHub Release 以原始 `.flac` 文件发布，不放入 ZIP Artifact。
- **FFT 产物：** 每次成功渲染 FLAC 后自动生成三张 Hann 窗 STFT 频谱图：2048/512、4096/1024、16384/4096（FFT 点数 / hop）；另生成 12 音级色度图、1 秒 RMS 动态曲线和 imperial_garden_fft_report.json。所有图像为带 .png 后缀的真实文件，供后续模型视觉分析；分析程序位于 scripts/analyze_audio.py。
- **构建诊断：** MIDI（.mid）、构建报告（.json）、构建日志（.log）和听音评审（.md/.json）保留各自的真实后缀；FFT 图像与报告作为独立 Artifact 上传。
- **构建失败处理：** 构建脚本逐阶段捕获并记录错误，生成 `build/report.json` 和 Actions Summary；环境安装和构建诊断步骤保留容错，MOSS 推理失败则以非零退出码明确标记 Workflow 失败。后续 Release 文件发布和诊断 Artifact 上传仍会执行。

## 听音评审后端

**默认使用 GitHub Actions CPU。** 每次 main 分支 push 构建都直接运行 `scripts/music_review.py`，使用 HOT-Step CPP CPU 版、Q4_K_M 语言模型、F16 音频塔和 4 个 CPU 线程。它不依赖 Kaggle Token，也不会因 Kaggle GPU 排队而延迟构建。

评审提示词采用 MIDI 渲染感知模式：每次运行从当前 `build/report.json`、生成的 MIDI 和对应 MMD 源文件生成明确的段落时间/小节映射、逐段逐轨起音/持续重叠音符矩阵、逐小节 velocity、CC11 事件、轨道首末音符时间、GM Program、段落角色说明与五声音阶约束。提示词特别区分小节编号与秒数，并同时统计每段每轨的新起音数量、持续时间与段落重叠的活动音符数量，以及从上一段延续而来的音符。起音数为 0 仅表示该段没有新音符开始；只有活动音符重叠数为 0，才能判断该段没有仍在发声的 MIDI 音符，但前一音符 note-off 后的释放尾音仍可能短暂可听。模型只能通过结构化 JSON 提出两类候选修改：已有音符的数值 velocity 微调，或修改既有 CC11 表达事件；音色、泛音、效果器、演奏技法、加音符等均不属于可执行范围。生成后由程序校验段落角色/时间范围、轨道活动时间、建议小节、参数类型、力度边界和 CC11 原始值；任一检查失败即拒绝本轮全部建议，不会自动修改 MMD。完整提示词与源事实保存在 `music_review.prompt.txt` Artifact 中。

在 GitHub 仓库 **Actions → Render music → Run workflow** 手动运行时，可以通过 `review_backend` 选择：

- `local`：GitHub Actions CPU，默认选项。
- `kaggle`：Kaggle 持久化 CPU Runtime + T4 推理。需要配置 `KAGGLE_API_TOKEN`。

push 事件没有手动输入参数，因此固定选择 `local`。只有手动运行并明确选择 `kaggle` 时才会调用 Kaggle。

### 本机 CPU 路径

CPU 路径直接运行 `scripts/music_review.py`，下载 Q4_K_M 语言模型、F16 音频塔和 HOT-Step CPP v1.6.0 CPU 运行时，然后把构建生成的 FLAC 转为 16 kHz 单声道 WAV 交给 MOSS-Music。它完整覆盖音频，不需要把音频截成片段。

这一路径的耗时取决于音频长度和 Actions Runner 性能。Run #15 的实测记录中，156.4 秒音频的 MOSS CPU 推理阶段耗时约 2361 秒（39.4 分钟）；模型和运行时首次下载时间另计。工作流为此设置了 240 分钟作业上限。

### 可选 Kaggle T4 路径

#### 首次启用

1. 在 GitHub 仓库 **Settings → Secrets and variables → Actions** 中添加 Repository secret：名称为 `KAGGLE_API_TOKEN`，值为 Kaggle 账户的 API access token（`KGAT_...`）。
2. 可以提前打开 **Actions → Prepare Kaggle MOSS Runtime → Run workflow**，手动预热 CPU Runtime；也可以在 **Render music → Run workflow** 中选择 `kaggle`，由评审脚本自动检查并准备 Runtime。
3. CPU Kernel 会把模型权重和 HOT-Step CUDA 运行文件写入 `/kaggle/working/moss_runtime`，作为 Kernel output 持久化。后续构建检测到该 Runtime 已完成就直接复用，不再重新下载模型。

准备阶段不请求 GPU。准备内容包括 Q8_0 语言模型、Q4_K_M 备用语言模型、F16 音频塔，以及 HOT-Step CPP v1.6.0 的 Linux CUDA 12.8 预编译运行时。这里使用上游已经发布的 CUDA 二进制包；无需在 Kaggle GPU 会话里编译或安装 CUDA 工具链。

#### 推理过程

选择 Kaggle 后，GitHub Actions 会同时更新用户下载入口 `latest-audio`，并为本次 commit 发布一个不可变的 `audio-<commit SHA>` FLAC 资产。Kaggle Kernel 使用该不可变 URL，避免排队期间 `latest-audio` 被后续构建覆盖而导致音频与 MIDI/MMD 上下文错配；随后再检查持久化 CPU Runtime。若它尚不存在或上次准备失败，工作流先提交并等待私有 CPU Kernel 完成；只有准备完成后才提交 Kaggle GPU Kernel `moss-music-review`。GPU Kernel 使用 `NvidiaTeslaT4` 加速器（Kaggle 的 T4 ×2 规格），挂载持久化运行时，并同时携带本轮构建的 MIDI、MMD、`report.json` 与不可变 FLAC URL，以生成和 CPU 后端一致的源上下文，最后将 `music_review.md`、`music_review.json`、`music_review.prompt.txt`、`kaggle_moss_inference.log` 和 `kaggle_runner_status.json` 取回 GitHub Actions Artifact。

Kaggle 的资源分配与排队时间由平台调度，无法保证提交后立即运行。当前固定使用的 Kaggle CLI 2.2.5 没有公开的 Kernel session 取消子命令；若 GitHub Actions 在远端 Kernel 仍排队时自动切回 CPU，远端任务可能随后才启动并占用 GPU。因此目前不做“排队超时后自动回退”，而是将 Kaggle 设为手动选择项；普通 push 始终走本机 CPU 路径。需要停止 Kaggle 工作时，应同时检查 Kaggle 侧 Kernel 状态，不能只依赖取消 GitHub Actions。

### 显存与量化策略

- **主模型：** Q8_0 语言模型 + F16 音频塔。上游将 Q8_0 作为推荐默认，量化误差较小；音频塔维持 F16，不做量化。
- **显存回退：** 首先尝试 Q8_0；检测到 CUDA 显存分配失败时，自动改用已预载的 Q4_K_M，再运行一次。Q4_K_M 体积较小，但与 Q8_0 的实际听音质量差异尚无本项目的独立 A/B 基准，因此它是内存兜底，不是默认首选。
- **双卡边界：** Kaggle Notebook 会看到两张 T4。HOT-Step CPP v1.6.0 的 `ace-caption` 为 MOSS 音频塔和语言模型共享一个 GGML backend，当前没有将单个 MOSS 模型切分到两张卡的实现。因此程序根据空闲显存选择一张 T4（`CUDA0` 或 `CUDA1`），另一张卡保持空闲；两张卡的 16 GB 显存不会合并为 32 GB。
- **F16 语言模型：** 全精度语言模型体积过大，不作为单张 16 GB T4 的部署目标。

### 评审产物与边界

- 评审报告固定为 `build/music_review.md`、`build/music_review.json`，同时合并回 `build/report.json` 并写入 Actions Summary。
- CPU 路径会额外保留模型原始输出 `build/music_review.raw.txt` 和本轮完整提示词 `build/music_review.prompt.txt`；Kaggle 路径会取回相同提示词，并附带推理日志和 Runner 状态文件。`music_review.json` 记录 `prompt_version`、提示词 SHA-256、逐轨源事实，以及逐段零事件冲突、时间线、轨道进入时间和结构化修改契约的审计结果。
- Kaggle 路径没有配置 `KAGGLE_API_TOKEN` 时，MOSS 步骤标记为 `skipped`；默认 CPU 路径不需要该 Secret。
- Kaggle Kernel 设为私有；模型文件保留在你的 Kaggle Kernel output 中。GitHub Actions 只取回评审报告和诊断日志，不会把约 15 GB 的模型文件上传到 GitHub Artifacts。
- 解释边界：模型提供听感描述和定性意见，不是客观音频质量评分器。精确调性、速度等事实仍以 MIDI 和本地分析为准；Q4_K_M 与 Q8_0 的音质差异尚无本项目独立对照结果。评审不会自动改写 MMD。

## 获取音频

合并到 `main` 后，GitHub Actions 会自动运行 `Render music` 工作流。

- **原始 FLAC：** [直接下载 imperial_garden.flac](https://github.com/liuxunchenglxc/my_midi_for_llm/releases/download/latest-audio/imperial_garden.flac)。该 Release 使用固定入口 `latest-audio`，每次 main 构建后覆盖为最新的原始 FLAC，不套 ZIP。
- **MIDI 与听音诊断：** 在仓库的 **Actions → Render music → 对应运行记录 → Artifacts** 下载 `imperial-garden-midi-review-<run>.zip`，内含 `imperial_garden.mid`、`report.json`、`build.log`、`music_review.md`、`music_review.json`、`music_review.raw.txt`、`music_review.prompt.txt`；选择 Kaggle 时还包括 `kaggle_moss_inference.log` 和 `kaggle_runner_status.json`。
- **FFT 分析：** 同一位置下载 `imperial-garden-fft-spectrograms-<run>.zip`，内含三张 FFT/STFT 频谱图、色度图、动态曲线和 `imperial_garden_fft_report.json`。

GitHub Actions Artifact 本身固定使用 ZIP 容器，因此只把 MIDI/诊断文件和 FFT 图片作为 Artifact；FLAC 则通过 Release asset 单独提供真实的 `.flac` 文件。

## 本地构建

要求 Python 3.12+、FluidSynth、FluidR3 GM SoundFont 和 FFmpeg。

```bash
sudo apt-get update
sudo apt-get install -y fluidsynth fluid-soundfont-gm ffmpeg
python -m pip install -r requirements.txt
python scripts/build.py
```

默认 SoundFont 路径为 `/usr/share/sounds/sf2/FluidR3_GM.sf2`。其他安装位置可以通过环境变量 `SOUNDFONT` 指定。

构建产物位于 `build/`。脚本采用报告式错误处理：失败详情记录在 `build/report.json`，脚本本身保持零退出码，以便 CI 仍然上传诊断产物。

## 源文件与说明

- [GPT 音乐创作约定](docs/GPT_COMPOSITION.md)
- [第一首作品](compositions/imperial_garden.mmd)
- [MIDI Markdown 规范](https://github.com/cjgdev/midi-markdown/blob/main/spec.md)
- [MIDI Markdown 项目](https://github.com/cjgdev/midi-markdown)
- [FluidSynth](https://www.fluidsynth.org/)

当前 MMD 依赖固定为 `midi-markdown==0.1.0`。该上游项目目前标记为 Alpha，因此本仓库固定版本并通过实际编译、MIDI 结构检查和音频探测验证构建结果；升级时应先验证，不自动追随上游最新版本。

默认使用 Ubuntu 提供的 `FluidR3_GM.sf2`。不同 SoundFont、FluidSynth 版本可能产生音色差异，因此 FLAC 是特定构建环境的渲染结果。

## Workflow 触发策略

- 仅在 `main` 分支发生音乐源文件、构建脚本、依赖或工作流变更时自动构建。
- PR 创建和更新不会触发构建；合并后只触发一次 main push 构建。
- PR 中的 Python 改动仅触发轻量语法检查和 MIDI 评审上下文单元测试，不会启动音乐渲染或长时间听音任务。
- push 事件的听音评审默认使用 GitHub Actions CPU；手动运行 `Render music` 时可选择 CPU（默认）或 Kaggle。
- 构建失败会被捕获并写入报告；作业采用容错配置，避免错误通知邮件。
