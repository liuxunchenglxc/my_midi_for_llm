# 御苑闲庭 · GPT Music Lab

这是一个以 MIDI Markdown（MMD）为唯一权威音乐源文件、由 GPT 负责创作与修改、由 Python 和 GitHub Actions 负责编译、双音源渲染及分析的音乐实验仓库。

当前作品 **《御苑闲庭》**：48 小节、76 BPM、4/4 拍，以 D 宫五声音阶（D、E、F#、A、B）作为当前版本全部有音高声部的音高材料。配器包含钢琴、大提琴、小提琴、弦乐合奏、Warm Synth Pad、Koto（GM 拨弦音色）和稀疏的 Tubular Bells（钟声音色）。Koto 不等同真实古筝，Tubular Bells 也不等同真实编钟。

## 音乐源文件与构建

唯一权威音乐源文件：

- [compositions/imperial_garden.mmd](compositions/imperial_garden.mmd)

同一份 MMD 编译为同一份 MIDI，再分别使用两套 SoundFont 渲染。两套音源不改变 MIDI 事件，差异用于比较音色与整体听感：

```text
MMD
  → MIDI Markdown validation
  → repository MMD-to-MIDI adapter
  → one canonical MIDI
       ├─ FluidSynth + FluidR3 GM
       │    → WAV → EBU R128 constant-gain calibration → FLAC
       │    → FFT/STFT, chromagram and RMS dynamics
       └─ FluidSynth + MuseScore General 0.2
            → WAV → EBU R128 constant-gain calibration → FLAC
            → FFT/STFT, chromagram and RMS dynamics
```

MIDI、WAV 和 FLAC 都是可再生成的构建产物，不应手工修改构建产物来代替源文件修改。每套渲染使用独立目录，报告中记录音源名称、音源文件 SHA-256、MIDI/FLAC SHA-256、响度和分析结果。

### 音源版本与许可

| 音源 | 用途 | 音源许可 | 获取方式 |
|---|---|---|---|
| FluidR3 GM | 基准渲染 | MIT | Ubuntu `fluid-soundfont-gm` |
| MuseScore General 0.2 | 并行对照渲染 | MIT | 官方 OSUOSL 下载，SHA-256 固定校验 |

MuseScore General 0.2 的 SF2 文件约 216 MB，构建从官方镜像下载，并按固定 SHA-256 校验；文件通过 GitHub Actions Cache 缓存，不提交到仓库，也不随 FLAC Release 分发。官方许可及音源作者/样本来源署名见 [licenses/THIRD_PARTY_NOTICES.txt](licenses/THIRD_PARTY_NOTICES.txt)。

- [MuseScore General 官方下载目录](https://ftp.osuosl.org/pub/musescore/soundfont/MuseScore_General/)
- [MuseScore General 官方许可说明](https://ftp.osuosl.org/pub/musescore/soundfont/MuseScore_General/MuseScore_General_License.md)
- [MuseScore SoundFonts Handbook](https://musescore.org/en/handbook/3/soundfonts-and-sfz-files)

SoundFont 本体的许可与使用它渲染出的 FLAC 许可是两个不同层次。MIT 许可继续适用于音源本体；本仓库不会把音源本体重新标记为 CC BY-NC-SA。

## 编曲与验证

当前编曲仍以 D、E、F#、A、B 五声音高素材为约束。最近一次调整将 Koto 拨弦动机提升为前景，并在主题 A 与再现段重复呈示；钢琴提供更清晰的中低音支点；大提琴、小提琴、弦乐合奏和 Pad 退为柔和衬底。钟声音色只作稀疏点缀。

构建程序逐轨检查 MIDI 音符；越出五声音高集合的音符会使构建验收失败。FLAC 采用恒定增益校准，不使用动态压缩，目标为 -18 LUFS，并限制真峰值。每份 FLAC 都写入并验证 CC BY-NC-SA 4.0 的 license URL 与 copyright 元数据，同时验证音频标签、响度和时长，再生成三种 FFT/STFT 频谱图、色度图和 RMS 动态曲线。

## 听觉反馈：MOSS 是耳朵，不是编曲决策者

两套 SoundFont 渲染结果**分别、独立地交给 MOSS-Music 盲听**。每份音频都会得到自己的听觉观察报告，不把两份音频合并后让模型猜测差异。

- MOSS 只接收当前那一份渲染音频和统一的中性听感提示词；不接收 MMD、MIDI、轨道列表、乐器清单、段落标记、调性、速度或创作意图。
- MOSS 的任务是描述第一听感、情绪氛围、突出的声音与音色、音乐流动感、层次变化和结尾印象。
- 提示词不要求它猜测调性、速度、拍号或精确时间点，也不要求修改方案或质量评分。
- MOSS 的输出是主观听觉观察，不是客观事实，也不是编曲指令。GPT 负责判断观察是否可信，并结合 MMD、MIDI、FFT/STFT、色度图和动态曲线决定是否修改。
- 任何实质性编曲修改都必须回到 MMD，再重新编译和渲染。

MOSS 使用 HOT-Step CPP v1.6.0。默认 GitHub Actions CPU 路径使用 Q4_K_M 语言模型和 F16 音频塔。两套音源依次执行独立盲听；第二次推理复用同一 Runner 上已下载的模型和运行时。手动运行工作流时仍可选择 Kaggle T4 后端，需要配置 `KAGGLE_API_TOKEN`。

## 构建产物

每套音源均在各自目录下生成：

- `imperial_garden.mid`：本次构建使用的 MIDI。
- `imperial_garden.flac`：对应 SoundFont 的无损音频。
- `report.json`：源文件、MIDI、SoundFont、FLAC 哈希，响度和频谱分析结果。
- `build.log`：构建阶段日志。
- `music_review.md/json`：对应 FLAC 的独立 MOSS 盲听报告。
- `music_review.raw.txt`、`music_review.prompt.txt`：模型原始观察和实际使用的提示词。
- 三张 FFT/STFT 频谱图、一张色度图和一张 RMS 动态曲线。

GitHub Actions 将两套构建目录及其分析报告上传为 Artifact。Release 中的 FLAC 作为原始 `.flac` 文件分别提供，不把 FLAC 塞进 ZIP。

## Release 命名与许可

每次成功构建创建一个按源码提交固定的 Release：

- Git tag：`audio-<12位commit SHA>`
- FluidR3 资产：`imperial-garden-fluidr3-<12位commit SHA>.flac`
- MuseScore General 资产：`imperial-garden-musescore-general-<12位commit SHA>.flac`
- 许可文件：`LICENSE-CC-BY-NC-SA-4.0.txt`
- 第三方声明：`THIRD_PARTY_NOTICES.txt`

两份 FLAC 均由项目对其拥有相应权利的编曲/录音成果发布，采用 **Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International（CC BY-NC-SA 4.0）**。该许可要求署名、禁止商业用途，并要求对改编作品采用相同许可。许可文件只覆盖 Release 中的 FLAC，不覆盖 MMD、MIDI、构建代码或 SoundFont 本体。

另外保留 `latest-audio` 作为滚动下载入口，始终包含两套最新 FLAC 及其许可/第三方声明文件。它只是便捷别名，不代替逐次构建的不可变 Release。

## 工作流触发

- main 分支上的 MMD、构建脚本、依赖、许可声明或工作流变更会触发双音源完整构建。
- 同一份 MIDI 分别由 FluidR3 GM 和 MuseScore General 渲染；两套渲染都成功后才发布双音源 Release。
- 两份 FLAC 分别运行 MOSS 盲听。一次听评失败不会阻止另一份听评执行，也不会撤销已经成功发布的音频。
- 构建验收失败时不会发布双音源 Release；诊断 Artifact 仍会尝试上传。
- 手动运行时可选择 CPU 或 Kaggle 后端；不能关闭 MOSS 听音环节。

## 本地构建

需要 Python 3.12+、FluidSynth、FluidR3 GM SoundFont、MuseScore General 0.2 SF2 和 FFmpeg。

```bash
sudo apt-get update
sudo apt-get install -y fluidsynth fluid-soundfont-gm ffmpeg
python -m pip install -r requirements.txt

# 单独构建 FluidR3 GM
BUILD_DIR=build/fluidr3 SOUNDFONT=/usr/share/sounds/sf2/FluidR3_GM.sf2 \
  SOUNDFONT_NAME="FluidR3 GM" python scripts/build.py

# MuseScore General 0.2
BUILD_DIR=build/musescore_general \
  SOUNDFONT="$HOME/.cache/soundfonts/MuseScore_General.sf2" \
  SOUNDFONT_NAME="MuseScore General 0.2" python scripts/build.py
```


## 三种编曲方案的盲听对照实验

本轮实验不覆盖原始 `compositions/imperial_garden.mmd`，而是在 `compositions/variants/` 中保留三份可独立复现的 MMD：

| 版本 | 主导声部 | 编曲差异 |
|---|---|---|
| Harp | 竖琴 | 拨弦动机承担主题，钢琴与弦乐提供支撑 |
| Piano | 钢琴 | 增加钢琴高音区的短句回应，竖琴退后，形成更明确的键盘步态 |
| Violin | 小提琴 | 在主题前段加入小提琴歌唱性旋律，竖琴与钢琴退为伴奏 |

三种版本均沿用 D、E、F#、A、B 五声音高集合、相同速度、拍号和曲式长度。它们不是单纯音量预设：各自改变了前景旋律的承担者、音符事件与声部平衡。

Actions 对每个版本分别以 FluidR3 GM 和 MuseScore General 渲染，因此应得到 6 份独立 FLAC。每份 FLAC 再以三个固定记录的采样种子进行 MOSS 盲听（共 18 份报告）。本轮温度设为 0.7；原先温度为 0 时，改变 seed 通常不能形成有效的随机采样对照。三种 seed 为 271828、314159、161803。提示词保持一致，MOSS 只接收单份音频，不接收版本名称、音源名称、编曲源文件或创作意图。

报告目录为 `build/reviews/<variant>/<soundfont>/seed-<seed>/`。实验 Artifact 同时保留六份 FLAC、每次听评的 Markdown/JSON/原始输出、对应 MIDI、FFT/STFT、色度图、动态曲线和构建日志。工作流只有在六份 FLAC 与十八份 Markdown 听评报告全部生成时才通过完整性验收。

解释结果时应将编曲版本、SoundFont 和 MOSS 采样差异分开考察。三次采样是同一模型对同一音频的重复观察，不是三名独立听众；不得把报告数量直接当作独立样本量。最终编曲决策仍由 GPT 结合听感报告、MMD/MIDI 和音频分析作出。
