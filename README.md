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
       ├──────────────────────────────┐
       ▼                              ▼
scripts/analyze_audio.py         MOSS-Music 8B Instruct
       │                         HOT-Step CPP / GGML CPU
       ├── FFT/STFT 2048 / 4096 / 16384
       ├── Chromagram                   │
       └── RMS dynamics                 ▼
       │                         build/music_review.md
       ▼                         build/music_review.json
build/*.png + FFT JSON                    │
       │                                  │
       └──────────────┬───────────────────┘
                      ▼
              独立分析 / 评审 Artifacts
```

- **唯一权威源文件：** `.mmd`。GPT 应修改音乐源文件，不应手工修改 MIDI 或 FLAC 构建产物。
- **MIDI 编译：** 使用锁定版本的 MIDI Markdown 解析器与事件展开器，由仓库内的 Python 适配器逐轨写入标准 MIDI。上游 CLI 的多轨编译/统计路径存在 `Track` AST 类型错误，因此不直接调用其 `compile` 子命令。
- **音频渲染：** FluidSynth 使用 General MIDI SoundFont 离线渲染。
- **五声约束：** 大提琴、小提琴、钢琴、弦乐、合成器等全部有音高声部的音符严格使用 D、E、F#、A、B；构建脚本逐轨检查全部 MIDI 音符，任何越界音符都会使该项验收失败。
- **最终音频：** 先测量 WAV 的 EBU R128 综合响度与真峰值，再用恒定增益校准到 -18 LUFS / -1 dBTP 上限，不使用动态压缩；最终为 44.1 kHz / 16-bit FLAC。独立上传为 FLAC 文件，Artifact 上传压缩级别设为 0。
- **FFT 产物：** 每次成功渲染 FLAC 后自动生成三张 Hann 窗 STFT 频谱图：2048/512、4096/1024、16384/4096（FFT 点数 / hop）；另生成 12 音级色度图、1 秒 RMS 动态曲线和 imperial_garden_fft_report.json。所有图像为带 .png 后缀的真实文件，供后续模型视觉分析；分析程序位于 scripts/analyze_audio.py。
- **构建诊断：** MIDI（.mid）、构建报告（.json）、构建日志（.log）和听音评审（.md/.json）保留各自的真实后缀；FFT 图像与报告作为独立 Artifact 上传。
- **构建失败处理：** 构建脚本逐阶段捕获异常，生成 `build/report.json` 和 Actions Summary；Workflow 与关键步骤也启用 `continue-on-error`，避免一次工具链故障形成失败通知邮件。

## 自动听音评审

FLAC 渲染完成后，Workflow 会调用 [HOT-Step CPP](https://github.com/scragnog/HOT-Step-CPP) 的原生 GGML `ace-caption`，让 [MOSS-Music-8B-Instruct](https://huggingface.co/OpenMOSS-Team/MOSS-Music-8B-Instruct) 直接读取最终 FLAC，并生成中文听音报告。

- **推理后端：** Linux CPU，不依赖 CUDA、T4 或外部推理 API。使用 HOT-Step CPP v1.6.0 的 Linux x64 CPU 发行包。
- **模型：** Q4_K_M 语言模型（约 5.2 GB）+ F16 音频塔（约 1.7 GB）。音频塔保持 F16，使用项目提供的音频特征注入实现；普通 llama.cpp 只加载语言模型不足以完成听音。
- **首次下载：** 约 6.9 GB 模型权重和约 147 MB CPU 运行包。Actions Cache 缓存模型权重；缓存被驱逐时会自动重新下载。
- **报告：** `build/music_review.md`、`build/music_review.json`，并写入 `build/report.json` 和 Actions Summary。评审报告随 MIDI 与诊断 Artifact 上传。
- **容错：** 听音步骤失败或超时会在报告中标记为 failed；FLAC 上传与 MIDI 构建产物仍然保留。
- **解释边界：** 模型提供听感描述和定性意见，不是客观音频质量评分器。Q4 量化版本与 Q8 的质量差异尚无独立对照结果；精确调性、速度等事实仍以 MIDI 和本地分析为准。评审不会自动改写 MMD。

CPU 推理会显著慢于 GPU，Workflow 超时窗口已相应放宽。仓库为公开仓库，使用 GitHub 标准公开 Runner；具体运行时间取决于音频长度、缓存状态和当时的 Runner 性能。

## 获取音频

合并到 `main` 后，GitHub Actions 会自动运行 `Render music` 工作流。打开仓库的 **Actions → Render music → 对应运行记录 → Artifacts**，会看到三个带扩展名的 ZIP Artifact：

- `imperial-garden-audio-<run>.zip`：内含 `imperial_garden.flac`。
- `imperial-garden-midi-review-<run>.zip`：内含 `imperial_garden.mid`、`report.json`、`build.log`、`music_review.md`、`music_review.json`。
- `imperial-garden-fft-spectrograms-<run>.zip`：内含三张 FFT/STFT 频谱图、色度图、动态曲线和 `imperial_garden_fft_report.json`。

GitHub Actions 以 ZIP 容器交付 Artifact；解压后每个文件都保留自己的正确扩展名。FLAC Artifact 的 ZIP 上传压缩级别为 0，不对 FLAC 本身重复压缩。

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
- 允许手动运行。
- 构建失败会被捕获并写入报告；作业采用容错配置，避免错误通知邮件。
