# 御苑闲庭 · GPT Music Lab

这是一个以 MIDI Markdown（MMD）为唯一音乐源文件、由 GPT 负责创作与修改、由 Python 和 GitHub Actions 负责编译、渲染及分析的音乐实验仓库。

当前作品为 **《御苑闲庭》**：48 小节、76 BPM、4/4 拍，以 D 宫五声音阶（D、E、F#、A、B）作为全部有音高声部的音高材料。配器为原声钢琴、大提琴、小提琴、弦乐合奏、Warm Synth Pad 和电钢琴。作品采用引子、主题 A、主题 B、发展、再现和尾声六段结构。

## 音乐源文件与构建

唯一权威音乐源文件：

- [compositions/imperial_garden.mmd](compositions/imperial_garden.mmd)

构建流程：

```text
MMD
  → MIDI Markdown validation
  → repository MMD-to-MIDI adapter
  → MIDI
  → FluidSynth + FluidR3 GM SoundFont
  → WAV
  → EBU R128 loudness measurement and constant-gain normalization
  → tagged 44.1 kHz / 16-bit FLAC
  → FFT/STFT spectrograms, chromagram and RMS dynamics
```

GPT 直接编辑 MMD。MIDI、WAV 和 FLAC 都是可再生成的构建产物，不应手工修改构建产物来代替源文件修改。

所有有音高声部均受 D、E、F#、A、B 五声音阶约束。构建程序逐轨检查 MIDI 音符；越界音符会使构建验收失败。FLAC 使用恒定增益校准，不使用动态压缩，并写入以下 Vorbis Comment 元数据：标题、艺术家、专辑、年份、流派、说明和曲目编号。构建会再次读取并验证这些标签。

## 听觉反馈：MOSS 是耳朵，不是审稿人

MOSS-Music 的唯一职责是**描述它实际从音频中听到了什么**。

- MOSS 只接收当前构建的 FLAC 单声道 16 kHz 音频，以及简短的听觉观察提示词。
- 不向 MOSS 提供 MMD、MIDI、轨道列表、段落标记、调性约束或创作意图，避免模型把源文件中的描述误当成听觉事实。
- MOSS 描述音色、音区、前景/背景、旋律走向、节奏、织体、动态、段落变化、结尾和可疑听感；不输出修改指令，不负责源文件审计，也不决定作品是否合格。
- GPT 负责读取 MOSS 的听觉观察，再与 MMD、MIDI 事件、FFT/STFT、色度图和动态曲线交叉核对。是否采纳某条观察、是否修改编曲以及如何修改，均由 GPT 决定。
- MMD 是修改入口。任何实质性修改都必须改 MMD，再重新编译、渲染和分析。

每次成功生成 FLAC 的 GitHub Actions 构建**都会自动运行 MOSS 听觉观察**，包括 main 分支 push 和手动触发。MOSS 听音是编曲反馈循环的固定环节，不提供默认关闭开关。构建完成后，听觉观察报告与 MIDI、频谱图、色度图和动态曲线一起上传为 Actions Artifacts。

MOSS 使用 HOT-Step CPP v1.6.0。默认 GitHub Actions CPU 路径使用 Q4_K_M 语言模型和 F16 音频塔；实际耗时取决于音频长度和 Runner 性能。手动运行工作流时仍可选择 Kaggle 后端，需要配置 `KAGGLE_API_TOKEN`。Kaggle 只是可选推理后端，不参与编曲决策。

## 构建产物

每次成功构建都会生成：

- `build/imperial_garden.mid`：MIDI 文件。
- `build/imperial_garden.flac`：带元数据的无损音频。
- `build/report.json`：源文件哈希、MIDI 检查、响度、音频元数据和 FFT 分析结果。
- `build/build.log`：构建阶段日志。
- `build/imperial_garden_fft_2048_hann.png`
- `build/imperial_garden_fft_4096_hann.png`
- `build/imperial_garden_fft_16384_hann.png`
- `build/imperial_garden_chromagram.png`
- `build/imperial_garden_dynamics.png`

GitHub Actions 将 MIDI、报告和日志作为一个 Artifact 上传；频谱图、色度图、动态曲线和 FFT JSON 作为另一个 Artifact 上传。Artifact 使用 ZIP 容器；FLAC 作为 Release 中的原始 `.flac` 文件单独提供。

## Release 命名与版本

每次成功构建都创建一个按源码提交固定的 Release：

- Git tag：`audio-<12位commit SHA>`
- Release 标题：`御苑闲庭 · Audio build <12位commit SHA>`
- 音频资产：`imperial-garden-<12位commit SHA>.flac`

该版本与对应的 Git commit 一一关联，不会被后续构建覆盖。

另外保留 `latest-audio` 作为滚动下载入口，始终指向最新成功构建。它只是便捷别名，不代替逐次构建的不可变 Release。

## 工作流触发

- main 分支上的 MMD、构建脚本、依赖或工作流变更会触发完整构建。
- Pull Request 不运行完整音频构建；只执行轻量检查。
- 每次成功渲染 FLAC 后自动运行 MOSS 听觉观察；手动运行工作流时只能选择 CPU 或 Kaggle 后端，不能关闭听音环节。
- 构建验收失败时不会发布 FLAC Release；诊断 Artifact 仍会尝试上传。
- MOSS 推理失败不会影响已经完成的构建产物和 Release。

## 本地构建

需要 Python 3.12+、FluidSynth、FluidR3 GM SoundFont 和 FFmpeg。

```bash
sudo apt-get update
sudo apt-get install -y fluidsynth fluid-soundfont-gm ffmpeg
python -m pip install -r requirements.txt
python scripts/build.py
```

默认 SoundFont 路径为 `/usr/share/sounds/sf2/FluidR3_GM.sf2`，也可以通过 `SOUNDFONT` 环境变量指定。
