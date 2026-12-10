# 御苑闲庭 · GPT Music Lab

这是一个以 MIDI Markdown（MMD）为权威音乐源文件、由 GPT 负责创作与修改、由 Python 和 GitHub Actions 负责编译、双音源渲染、听感记录及音频诊断的音乐实验仓库。

当前对照实验保留三种编曲版本：竖琴主导（Harp）、钢琴主导（Piano）和小提琴主导（Violin）。作品采用 48 小节、76 BPM、4/4 拍，并将 D、E、F#、A、B 作为当前有音高声部的五声音高素材。配器包含钢琴、大提琴、小提琴、弦乐合奏、Warm Synth Pad、Orchestral Harp（GM 46）及稀疏 Tubular Bells（GM 14）；GM 音色不等同于真实古筝或编钟采样。

## 音乐源文件与构建

三份实验源文件：

- [Harp：compositions/variants/imperial_garden_harp.mmd](compositions/variants/imperial_garden_harp.mmd)
- [Piano：compositions/variants/imperial_garden_piano.mmd](compositions/variants/imperial_garden_piano.mmd)
- [Violin：compositions/variants/imperial_garden_violin.mmd](compositions/variants/imperial_garden_violin.mmd)

原始基线文件 [compositions/imperial_garden.mmd](compositions/imperial_garden.mmd) 保留，不被本轮三版本实验覆盖。

每种编曲只编译一份 canonical MIDI。该 MIDI 分别交给两套 SoundFont 渲染，因此同一编曲的 FluidR3 与 MuseScore General FLAC 使用相同 MIDI 事件：

~~~~text
三份 MMD
  → 每份编译一份 canonical MIDI
  → 每份 MIDI 分别渲染：
       ├─ FluidSynth + FluidR3 GM
       │    → FLAC + FFT/STFT、色度图、动态曲线
       └─ FluidSynth + MuseScore General 0.2
            → FLAC + FFT/STFT、色度图、动态曲线

6 份 FLAC → 每份音频 3 次 MOSS 盲听 → 18 份听感报告
~~~~

MIDI、FLAC 和诊断图都是可再生成的构建产物；不应手工修改构建产物来代替 MMD 源文件修改。每份构建报告记录源文件、MIDI、SoundFont、FLAC 的哈希及响度和频谱分析结果。

### 音源版本与许可

| 音源 | 用途 | 音源许可 | 获取方式 |
|---|---|---|---|
| FluidR3 GM | 基准渲染 | MIT | Ubuntu 的 fluid-soundfont-gm 软件包 |
| MuseScore General 0.2 | 对照渲染 | MIT | 官方 OSUOSL 下载，SHA-256 固定校验 |

MuseScore General 0.2 的 SF2 文件约 216 MB，构建从官方镜像下载并按固定 SHA-256 校验；文件通过 GitHub Actions Cache 缓存，不提交到仓库，也不随 Release 分发。官方许可及音源作者/样本来源署名见 [licenses/THIRD_PARTY_NOTICES.txt](licenses/THIRD_PARTY_NOTICES.txt)。

- [MuseScore General 官方下载目录](https://ftp.osuosl.org/pub/musescore/soundfont/MuseScore_General/)
- [MuseScore General 官方许可说明](https://ftp.osuosl.org/pub/musescore/soundfont/MuseScore_General/MuseScore_General_License.md)
- [MuseScore SoundFonts Handbook](https://musescore.org/en/handbook/3/soundfonts-and-sfz-files)

SoundFont 本体的许可与使用它渲染出的 FLAC 许可是两个不同层次。MIT 许可继续适用于音源本体；本仓库不会把 SoundFont 本体重新标记为 CC BY-NC-SA。

## 编曲与验证

三个版本共享相同的速度、拍号、曲式长度和五声音高集合，但改变前景声部的承担者与声部内容。构建程序逐轨检查 MIDI 音符；越出 D、E、F#、A、B 五声音高集合的音符会使构建验收失败。

FLAC 采用恒定增益校准，不使用动态压缩，目标为 -18 LUFS，并限制真峰值。每份 FLAC 写入并验证音频标签、CC BY-NC-SA 4.0 license URL、响度和时长，然后生成三种 FFT/STFT 频谱图、色度图和 RMS 动态曲线。

## 听觉反馈：MOSS 是耳朵，不是编曲决策者

每份 FLAC 都独立交给 MOSS-Music 进行三次盲听：

- 3 种编曲 × 2 种音色库 × 3 个随机种子 = **18 份报告**。
- 三个 seed：271828、314159、161803；temperature 为 0.7。
- MOSS 只接收当前音频和统一的中性听感提示词；不接收 MMD、MIDI、轨道列表、乐器清单、段落标记、调性、速度、编曲版本名称或创作意图。
- MOSS 描述第一印象、氛围、突出的声音与音色、流动感、层次变化和结尾印象；不猜测乐理参数、不提出修改方案、不做质量评分。
- MOSS 的输出是主观听觉观察，不是客观事实，也不是编曲指令。GPT 负责判断观察是否可信，并结合 MMD、MIDI、FFT/STFT、色度图和动态曲线决定是否修改。
- 三次随机采样是同一模型对同一音频的重复观察，不是三名独立听众；不得把报告数当作独立听众样本量。

MOSS 使用 HOT-Step CPP v1.6.0。默认 Actions CPU 路径使用 Q4_K_M 语言模型和 F16 音频塔。

### MOSS 临时音频处理

HOT-Step CPP 的 Linux 音频入口需要 WAV。每个渲染条件只把 FLAC 转换为一份 48 kHz、双声道、16-bit PCM WAV，供该条件下的三个随机种子共用。三次推理结束后立即删除该 WAV。它不会被重复转换三次，也不会进入 Artifact。

## GitHub Actions Summary

Actions 的 Summary 是本实验的主要可读报告入口，不要求先下载 Artifact 才能理解结果。

Summary 包含：

1. 实验提交 SHA、三种编曲、两种音色库和三个固定随机种子。
2. 六个渲染条件各自的构建检查，标题明确标记编曲版本和 SoundFont。
3. 每份 MOSS 报告的独立标题，例如 **Harp / FluidR3 GM / seed 271828**。
4. 每份报告的版本、音色库、随机种子、输入 FLAC 文件名与 SHA-256、状态、模型和运行环境。
5. **18 份 MOSS 实际生成的完整听感正文**，而不是只有下载链接或报告文件名。
6. Release 地址、9 份音频资产的组成、Artifact 内容和中间文件排除情况。

即使 Artifact 过期、下载失败或用户不下载，仍可直接在 Actions Summary 中逐份阅读和比较全部 18 份听感报告。

## Release：FLAC 与 MIDI 分别提供

每次六份 FLAC 全部构建和验证成功后，工作流创建一个按源码提交固定的 GitHub Release：

- Git tag：audio-<12位commit SHA>
- 6 份独立 FLAC：每种编曲分别提供 FluidR3 GM 和 MuseScore General 0.2 两个版本。
- 3 份独立 MIDI：每种编曲一份 canonical MIDI，与该编曲的两份 FLAC 配套。
- AUDIO-CC-BY-NC-SA-4.0.txt：FLAC 音频许可说明。
- THIRD_PARTY_NOTICES.txt：SoundFont 第三方声明。

文件命名：

| 类型 | 命名模式 |
|---|---|
| MIDI | imperial-garden-<variant>-<12位commit SHA>.mid |
| FluidR3 FLAC | imperial-garden-<variant>-fluidr3-<12位commit SHA>.flac |
| MuseScore FLAC | imperial-garden-<variant>-musescore-general-<12位commit SHA>.flac |

其中 variant 为 harp、piano 或 violin。同一编曲的两份 FLAC 共用相同 MIDI。九份 MIDI/FLAC 文件作为独立 Release 资产上传，**不把 FLAC 或 MIDI 打包进 ZIP**。

**许可范围必须区分：**随附的 CC BY-NC-SA 4.0 音频许可声明只适用于 Release 中的 FLAC，不自动扩展到 MMD、MIDI、构建代码或 SoundFont 本体。MIDI 作为对应编曲的配套文件发布，但本次变更不擅自改变它的许可状态。

Release 在六份渲染均成功后发布；后续 MOSS 盲听失败不会撤销已经成功发布的 FLAC/MIDI。

## 实验分析 Artifact：只保留诊断材料

Actions Artifact 与音频 Release 分离。Artifact 不包含六份 FLAC，也不包含任何临时 WAV。

Artifact 保留：

- 18 份 music_review.md 和 18 份 music_review.json，目录按编曲、音色库和 seed 区分。
- 6 份构建 report.json、6 份 build.log。
- 6 组 FFT/STFT 频谱图、色度图、动态曲线和对应 FFT JSON。
- 3 份 canonical MIDI 和 3 份实验 MMD 源文件。
- FLAC 许可说明和第三方声明。

Artifact 明确排除：

- 6 份 FLAC（它们在 Release 中以独立文件提供）。
- 6 份 FluidSynth Float32 中间 WAV。
- 18 次推理原本会各自生成的 PCM16 WAV；现在改为每种音频条件共享一份，推理后删除。
- 重复复制的 MIDI、构建报告、MOSS 原始输出和模型运行时文件。
- SoundFont 与 MOSS 模型权重。

Artifact 保留期为 30 天。这样下载 Artifact 只用于分析，不会再把近 1 GB 的无损音频和重复 PCM 中间文件塞进诊断 ZIP。

## 工作流触发与失败处理

- main 分支上的 MMD、构建脚本、依赖、许可文件或工作流变更会触发完整实验。
- PR 分支不会触发这条 main push 工作流；合并到 main 后才构建。
- 六份 FLAC 和三份 MIDI 通过验证后发布不可变 Release。
- MOSS 对每份音频分别运行三次；每份 Markdown/JSON 都包含编曲、SoundFont、seed 和输入音频 SHA-256。
- 即使 MOSS 某次失败，工作流仍会尝试上传已经生成的诊断 Artifact；Summary 会标记失败项。
- Summary 始终写入实验设计、逐份听感正文、构建结果、Release 地址和 Artifact 内容说明。

## 本地构建

需要 Python 3.12+、FluidSynth、FluidR3 GM SoundFont、MuseScore General 0.2 SF2 和 FFmpeg。

~~~~bash
sudo apt-get update
sudo apt-get install -y fluidsynth fluid-soundfont-gm ffmpeg
python -m pip install -r requirements.txt

# 示例：构建一个编曲版本的 FluidR3 GM 渲染
SOURCE_FILE=compositions/variants/imperial_garden_harp.mmd \
BUILD_DIR=build/harp/fluidr3 \
SOUNDFONT=/usr/share/sounds/sf2/FluidR3_GM.sf2 \
SOUNDFONT_NAME="FluidR3 GM" python scripts/build.py
~~~~
