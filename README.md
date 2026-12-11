# 御苑闲庭 · GPT Music Lab

这是一个以 MIDI Markdown（MMD）为权威音乐源文件、由 GPT 负责作曲与修改、由 Python 和 GitHub Actions 负责编译、双音源渲染、盲听记录及音频诊断的音乐实验仓库。

当前保留三套**从零创作、彼此独立**的 48 小节完整编曲。三套作品共享 D 大调与相同的听觉意象，但采用不同的主题旋律、节奏句法、主奏乐器和声部织体。

| 版本 | 主奏与配器 | 音乐组织 |
|---|---|---|
| 海棠映日（Harp） | 竖琴、低音、弦乐、长笛、拨弦、马林巴 | 流动分解句、上行跳跃与短促回应 |
| 晴光拾阶（Piano） | 钢琴、低音、弦乐、长笛、拨弦、Celesta | 弱起切分、错位节奏与明亮和弦回应 |
| 花影流光（Violin） | 小提琴、大提琴、钢琴、长笛、拨弦、Vibraphone | 歌唱性长短句、跨小节呼吸与声部接力 |

三套作品均使用 **D 大调**：D、E、F#、G、A、B、C#。这是完整的大调音阶，不是 D 宫五声音阶；和声以 D、G、A 大三和弦为核心，避免小调和弦及小调旋律重心。

## 创作目标与听感验收

核心意象是**明媚的阳光穿过轻柔的海棠**。听感应当明亮、温暖、轻盈、舒展，有自然的前进感和清楚的大调归属。不是忧郁、沉思、孤独、庄严或长时间悬浮，也不是机械地堆叠高音与快速音符来制造“明亮”。

作品必须通过旋律本身表达目标：有可记忆的主题、有方向的乐句、有呼吸和回应、有段落发展，并在 D 大调中明确收束。MOSS 仍只执行音频盲听，不接收创作目标、MMD、MIDI、轨道清单、调性或版本名称；它描述听感，不负责作曲或提出修改方案。

## 本轮作曲标准

- **长度：** 每套恰好 48 小节，4/4 拍。
- **调性：** D 大调，完整使用 D、E、F#、G、A、B、C#；不得再以五声音阶替代大调。
- **和声：** 以 D、G、A 大三和弦构建清晰的主—下属—属—主关系；避免 Bm、Em 等小调和弦成为段落支点。
- **配器：** 每套至少 6 种不同 GM 乐器，优先选用 FluidR3 GM 与 MuseScore General 中成熟、稳定的音色。
- **作曲：** 三套必须具有独立的主题、节奏身份、旋律发展与声部关系；不能用同一首曲子换音色冒充不同作品。
- **曲式：** 1–4 小节引入，5–12 小节主题，13–20 小节展开，21–28 小节桥段，29–36 小节发展，37–44 小节主题再现，45–48 小节尾声。
- **收束：** 末段回归 D 大调主和弦，避免开放式或未解决结尾。

## 音符差异率：38.2%–61.8%

三套编曲两两比较，**总谱差异率和主奏旋律差异率都必须落在 38.2%–61.8% 的闭区间内**。低于下限说明作品过于相似；高于上限则说明共享的音乐材料过少，不符合本实验对共同创作主题与独立表达的要求。

事件身份仍按绝对起点（MIDI tick）、音高和时值（tick）计算；力度、音色、轨道名和 channel 不参与差异计算。重复音符按多重集合匹配。差异率只用于约束作品之间的材料关系，不能替代听感和作曲质量判断。

## 音乐源文件与构建

三份 MMD 是唯一音乐源文件：

- [Harp：compositions/variants/imperial_garden_harp.mmd](compositions/variants/imperial_garden_harp.mmd)
- [Piano：compositions/variants/imperial_garden_piano.mmd](compositions/variants/imperial_garden_piano.mmd)
- [Violin：compositions/variants/imperial_garden_violin.mmd](compositions/variants/imperial_garden_violin.mmd)

每套 MMD 编译一份 canonical MIDI；同一份 MIDI 分别由 FluidR3 GM 与 MuseScore General 0.2 渲染，得到 6 份 FLAC、6 份频谱/动态诊断和 6 份独立 MOSS 盲听报告。

## 音源版本与许可

| 音源 | 用途 | 音源许可 | 获取方式 |
|---|---|---|---|
| FluidR3 GM | 基准渲染 | MIT | Ubuntu 的 fluid-soundfont-gm 软件包 |
| MuseScore General 0.2 | 对照渲染 | MIT | 官方 OSUOSL 下载，SHA-256 固定校验 |

SoundFont 本体许可与使用它渲染出的 FLAC 许可是两个不同层次。随附的 CC BY-NC-SA 4.0 音频许可声明只适用于 Release 中的 FLAC，不自动扩展到 MMD、MIDI、构建代码或 SoundFont 本体。

## 听觉反馈：MOSS 是耳朵，不是编曲决策者

每份 FLAC 独立交给 MOSS-Music 进行一次中性盲听：

- 3 套编曲 × 2 种音色库 × 1 个固定 seed = 6 份报告。
- MOSS 只接收音频和统一的中性听感提示词，不接收 MMD、MIDI、乐器清单、调性、速度、版本名称或创作意图。
- MOSS 描述第一印象、氛围、突出声音、流动感、层次变化和结尾印象；不猜测乐理参数、不提出修改方案、不做质量评分。
- GPT 负责将听感报告与实际音频、MMD、MIDI、FFT/STFT、色度图和动态曲线交叉核对，再决定是否修改。

## GitHub Actions Summary

Summary 是实验的主要可读报告入口，包含实验提交、三套编曲、两种音色库、差异率验收、6 份完整 MOSS 听感正文、Release 地址和 Artifact 说明。即使 Artifact 过期或未下载，也应能直接在 Summary 中理解本轮结果。

## Release：FLAC 与 MIDI 分别提供

每次 6 份 FLAC 全部构建、验收成功后，工作流创建按源码提交固定的 GitHub Release：

- 6 份独立 FLAC：每套编曲对应 FluidR3 GM 与 MuseScore General 0.2 两种渲染。
- 3 份独立 MIDI：每套编曲一份 canonical MIDI。
- FLAC、MIDI 均作为独立资产上传，不打包进 ZIP。
- FLAC 适用随附的 CC BY-NC-SA 4.0 音频许可声明；该声明不扩展到 MIDI 或 SoundFont。

## 实验分析 Artifact

Artifact 只保留诊断材料，不包含 FLAC 或临时 WAV：6 份 MOSS Markdown/JSON、6 份构建报告和日志、差异报告、6 组 FFT/STFT/色度/动态诊断、3 份 canonical MIDI、3 份 MMD 和许可声明。

## 工作流触发与失败处理

- main 分支上的 MMD、构建脚本、依赖、许可文件或工作流变更触发完整实验。
- PR 分支不会触发这条 main push 工作流；合并到 main 后才构建。
- 每套作品必须恰好 48 小节、D 大调，并至少使用 6 种不同 GM 乐器。
- 三组总谱和主奏旋律的两两差异率均须处于 38.2%–61.8%；任何一项超出范围，构建在发布前失败。
- 六份 FLAC 和三份 MIDI 通过验证后发布；MOSS 报告逐份标记版本、音色库、seed 和输入音频。

## 本地构建

需要 Python 3.12+、FluidSynth、FluidR3 GM SoundFont、MuseScore General 0.2 SF2 和 FFmpeg。

```bash
sudo apt-get update
sudo apt-get install -y fluidsynth fluid-soundfont-gm ffmpeg
python -m pip install -r requirements.txt

EXPERIMENT_VARIANT=harp \
EXPERIMENT_LEAD_TRACK=harp \
SOURCE_FILE=compositions/variants/imperial_garden_harp.mmd \
BUILD_DIR=build/harp/fluidr3 \
SOUNDFONT=/usr/share/sounds/sf2/FluidR3_GM.sf2 \
SOUNDFONT_NAME="FluidR3 GM" python scripts/build.py

python scripts/validate_arrangements.py --build-dir build --min-difference 38.2 --max-difference 61.8
```


需要 Python 3.12+、FluidSynth、FluidR3 GM SoundFont、MuseScore General 0.2 SF2 和 FFmpeg。

```bash
sudo apt-get update
sudo apt-get install -y fluidsynth fluid-soundfont-gm ffmpeg
python -m pip install -r requirements.txt

# 示例：构建竖琴主奏版本的 FluidR3 GM 渲染
EXPERIMENT_VARIANT=harp \
EXPERIMENT_LEAD_TRACK=harp \
SOURCE_FILE=compositions/variants/imperial_garden_harp.mmd \
BUILD_DIR=build/harp/fluidr3 \
SOUNDFONT=/usr/share/sounds/sf2/FluidR3_GM.sf2 \
SOUNDFONT_NAME="FluidR3 GM" python scripts/build.py

# 比较三份 canonical MIDI 的总谱及主奏旋律差异
python scripts/validate_arrangements.py --build-dir build --threshold 38.2
```
