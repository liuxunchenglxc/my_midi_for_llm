# 御苑闲庭 · GPT Music Lab

这是一个以 MIDI Markdown（MMD）为权威音乐源文件、由 GPT 负责作曲与修改、由 Python 和 GitHub Actions 负责编译、双音源渲染、盲听记录及音频诊断的音乐实验仓库。

当前保留三套**从零创作、彼此独立**的 48 小节完整编曲。三套作品共享 D 大调五声音阶和春日庭园意象，但分别采用不同的主题旋律、节奏句法、主奏乐器与声部织体：

| 版本 | 主奏体系 | 速度 | 音乐组织 |
|---|---|---:|---|
| 海棠映日（Harp） | 竖琴分解主题、段落性短弦乐和声、错位拨弦脉冲与分段低音、Koto/长笛回应与马林巴点彩 | 112 BPM | 上下行分解、跳跃回应、薄织体桥段与动机回归 |
| 晴光拾阶（Piano） | 钢琴弱起与双手对答、短弦乐和声、错位低音与拨弦脉冲、长笛回应和Celesta点彩 | 112 BPM | 弱起、错位重音、左右手对答与节奏移位 |
| 花影流光（Violin） | 小提琴长句、大提琴低线、段落性短弦乐和声、钢琴和弦回应、Koto与拨弦脉冲 | 112 BPM | 跨小节歌唱句、长短句转换、音域发展与主题回归 |

三套作品均使用 **D 大调五声音阶**：D、E、F#、A、B。五声音阶是大调色彩的音高材料，不等于小调；以 D 为主音、D 大三和弦（D–F#–A）为稳定中心，辅以 D6、开放五度和 A sus2（A–B–E）色彩。G 与 C# 不属于本轮音高集合，因此不能把和声描述为标准 D 大调 I–IV–V 进行。每套作品使用至少 6 种不同 GM 乐器，优先采用 FluidR3 GM 与 MuseScore General 中成熟的标准音色。

## 创作目标与听感验收

以下目标按优先级排列；技术指标和实验流程只用于服务这些目标，不能替代实际音乐质量。

1. **整体意境：** 创作明亮、温暖、轻盈、舒展且富有春日庭园气息的作品，避免忧郁、沉重和缺乏方向感。
2. **生命力：** 不仅要有温暖的音色和织体，还要让旋律、节奏与声部互动自然流动，形成真实的生命力。
3. **音乐叙事：** 让主题具有辨识度，通过发展、变化、回归和收束形成完整的音乐表达。
4. **有机配器：** 让不同乐器承担明确且相互配合的音乐角色，而不是简单堆叠音色。
5. **独立创作：** 三个版本必须是各有创作思路的完整作品，而不是同一份编曲的简单变体。
6. **听感验证：** 以实际音频为最终依据，结合 MOSS 盲听和音乐分析持续改进；MOSS 负责反馈感受，不负责作曲。
7. **Actions 异常隔离：** Actions 中所有可控代码路径的异常均须通过 `try/catch` 捕获并在工作流内部处理；异常详情仅用于内部诊断，不向用户邮箱发送错误信息或失败通知。

MOSS 仍然执行**音频盲听**：模型只接收当前渲染音频和统一的中性听感提示词，不接收创作目标、MMD、MIDI、轨道列表、乐器清单、段落标签或版本名称。这样可以检验音乐能否在不被提示的情况下自然传达基本气质。模型报告是主观观察，不是客观真值；乐器识别、调性、速度等细节若与 MIDI 不符，不应当作为事实采信。

## 作曲实验方法（本轮执行标准）

- **长度：** 每套恰好 48 小节，4/4 拍。
- **调性：** D 大调五声音阶，严格使用 D、E、F#、A、B；以 D 为主音并保持明确的大调和声与终止，不能把五声音阶误解成小调。
- **和声：** 以 D 大三和弦、D6、开放五度和 A sus2 建立明朗的 D 主音中心；G 与 C# 超出当前五声音阶，不将其写成标准 I–IV–V。
- **配器：** 每套至少 6 种不同 GM 乐器；优先使用两套音色库中成熟、稳定的标准音色。乐器进入时机、低音节奏、和弦长度和回应位置必须因作品而异，不得复制统一伴奏模板。
- **曲式：** 1–4 小节引入，5–12 小节主题，13–20 小节展开，21–28 小节对比桥段，29–36 小节高潮发展，37–44 小节主题再现，45–48 小节尾声。必须通过实际声部密度、音区、节奏与动态表达段落，而不只是写 Marker。

三个版本必须是三个完整的作曲方案，而不是乐器消融、音色替换或随机音符变体。每个版本都要落实：

- **主题材料：** 有辨识度的核心动机，以及动机的重复、变奏、扩展和回归。
- **旋律句法：** 乐句起点、呼吸位置、发展方向和句尾落点；避免持续下行、机械循环和无意义跳音。
- **节奏组织：** 各版本采用不同的节奏身份，包括脉动、弱起/切分、长短音比例和疏密变化。
- **声部关系：** 伴奏不能机械复制主旋律；应承担低音推进、对位、呼应、节奏支撑或留白。
- **曲式过程：** 引入主题、形成对比、发展材料、回归主题并完成收束。段落标记只是说明，音乐本身必须听得出变化。

本轮三种作曲构思：

1. **Harp / 海棠映日：** 主奏以分解音型形成流动的水线，主题之间加入跳跃回应；Koto与长笛只在乐句呼吸处进入，低音随段落移动，桥段明显减薄，高潮再以高音区分解句推进。
2. **Piano / 晴光拾阶：** 钢琴同一主奏轨道内兼顾双手：低音支点与高音切分错位出现，弱起和休止构成步伐；弦乐只在少数节点托起和声，拨弦与Celesta不形成固定循环。
3. **Violin / 花影流光：** 小提琴以跨小节的长短句承担叙述，大提琴不复制根音模板而形成独立低音线；钢琴只在乐句节点轻触和弦，Koto与拨弦提供稀疏回应。

三套作品共享一个四小节的“庭园动机”，但只在主题、展开、高潮和再现四处出现。它是作品之间的可辨识联系，不是贯穿全曲的伴奏模板；其余主奏材料、低音节奏、和弦进入方式和点缀声部均分别创作。

**每轮流程：** GPT 独立完成三个完整总谱 → 编译 canonical MIDI → 双音源渲染 → MOSS 只听实际音频并描述听感 → GPT 对照创作目标、MIDI、FFT/STFT、色度图和动态曲线判断 → 下一轮重新作曲。MOSS 不负责作曲、不提出编曲方案，也不接收创作目标或源文件。

**判断边界：** 不低于 38.2% 是音乐材料相似度的机器约束，不是作曲质量评分。低于下限说明作品过于相似，高于上限说明共享材料不足；真正验收仍看主题是否可辨识、乐句是否自然、声部是否各司其职、段落是否形成过程，以及盲听是否接近目标听感。

## 分轨响度与浮点混音

第 47–48 轮暴露出一个关键问题：主奏音符数量占比不能代表实际听觉响度。钢琴的瞬态、音色库的力度响应、持续弦乐的长时值，以及短促点缀声部的峰值特征，都不能用音符数量或 CC7 数值替代。因此，构建改为逐个 MIDI 声部独立渲染、测量与混合。

### MMD 中的人工距离增益表

每份 MMD 在 YAML frontmatter 中使用 `mix.distance_gain_db` 声明各个有音高声部的**人工距离/空间层次增益** \(d_i\)，单位为 dB。它描述乐器相对于基准声部的远近，不负责补偿 SoundFont 本身的音量差。示例：

```yaml
mix:
  distance_gain_db:
    piano: -4.0
    bass: -0.5
    strings: -1.0
    flute: -1.5
    pizzicato: -2.0
    celesta: -1.5
    warm_string_bed: -3.0
    pizzicato_pulse: -1.5
    bass_walk: -0.5
```

每个含音符的 MIDI 轨道必须有且只有一个距离增益声明；缺失、额外、非有限或超出 -18 至 +12 dB 的数值都会令构建失败。**这张表必须保留为人工空间设计参数**，不能用自动响度补偿取代。第一轨的距离增益也按表执行；例如钢琴版主奏轨的 \(-4\) dB 仍然有效，不会因它同时是响度基准而被强制改成 0 dB。

### 两阶段响度处理：先校准音色，再模拟距离

不同 SoundFont 对不同 GM 乐器的输出响度可能相差数十 LU。直接对原始分轨施加 \(d_i\)，就会把音色库的固有响度差误当成空间距离，造成某些本来应该在近处的乐器反而小几十 dB。

每种 SoundFont、每份 MIDI 都独立测量各条分轨的 EBU R128 integrated loudness。以 MIDI 中**第一条有音符的轨道**为响度基准，记其测量值为 \(x_1\)，第 \(i\) 条分轨的测量值为 \(x_i\)，MMD 人工距离增益为 \(d_i\)。程序实际施加：

\\[
g_i=(x_1-x_i)+d_i
\\]

因此校准并应用距离增益后的分轨响度为：

\\[
y_i=x_i+g_i=x_1+d_i
\\]

这意味着：先消除不同音色输出响度造成的偏差，使所有乐器都处于第一轨的基准响度；再按人工表 \(d_i\) 形成前后距离与层次。第一轨自身也会应用表中指定的 \(d_1\)。每种音源重新测得自己的 \(x_1\) 和 \(x_i\)，但不会改写 MMD 中的人工距离设计。

这不是把所有分轨最终归一到相同 LUFS：最终响度仍严格遵循 \(x_1+d_i\)，由人工距离表决定。分轨的峰值、RMS 和 crest factor 继续记录，用于检查不同音色的瞬态差异；整曲最后仍通过恒定增益母带处理控制输出响度和 true peak，不使用动态压缩。

### 实际信号链

\`\`\`text
canonical MIDI + MMD
    ├─ 按每个有音高轨道拆分 MIDI（保留 master 时间线）
    ├─ FluidSynth 独立渲染每条声部为 48 kHz / stereo / float32 WAV
    ├─ 每条声部测量 EBU R128 integrated LUFS、true peak、RMS、sample peak、crest factor
    ├─ 先计算响度基准补偿 \(x_1-x_i\)，再应用 MMD mix.distance_gain_db
    ├─ float64 累加所有声部，输出 float32 预母带 WAV
    ├─ 整曲测量响度与 true peak
    ├─ 恒定增益母带归一化：目标 -20 LUFS，true-peak ceiling -1 dBFS
    └─ 最后一次性转换为 16-bit FLAC，并使用 triangular dither
\`\`\`

分轨只在构建临时目录中存在，不把几十条 WAV 加入 Release 或 Artifact。每种编曲、每套音色库都会生成 stem_mix_report.json，列出每条声部的 GM patch、音符数、Pan CC10、分轨响度、真峰值、RMS、crest factor、MMD 相对增益和增益后估计响度。GitHub Actions Summary 直接展示同一张分轨表，便于比较 FluidR3 GM 与 MuseScore General 0.2 对同一声部的不同响应。

母带仍然只做恒定增益，不使用动态压缩。只有最终 FLAC 编码阶段才从 float 量化为 16-bit PCM；MIDI 力度层次和混音动态不会被中途的 16-bit stem 文件破坏。

### 声像和空间层次

MIDI CC10 控制左右声像，0 为最左、64 为中央、127 为最右。本轮对主奏保持中央定位，低音略偏左，拨弦、木管和高音点缀分布在不同侧，形成克制的立体声宽度。CC10 不等于前后距离；前后层次仍由相对增益、CC91 混响发送、音色起音和音域共同建立。标准 MIDI 没有通用的“后排”位置字段。

### 编曲改进原则

持续弦乐不再几乎贯穿全曲。它改为主题、展开、高潮和再现节点上的短和弦，在 21–28 小节的对比桥段明显退出，让主奏和短回应获得空间。和弦以 D、F#、A 的 D 大三和弦为主要落点，避免长时间停留在 A–B–E 悬置色彩上。

拨弦声部从零星装饰改为有呼吸的错位脉冲，但不使用从头到尾机械重复的固定节奏；低音补充只在主题与高潮相关段落进入，和已有低音线形成接续，而不是无差别叠加第二条全曲低音。 三首作品在拨弦层共享 36 个轻量的“庭园步伐”事件，作为系列记忆标记；其音色响度被压低，位置与力度保留呼吸变化。主奏、持续弦乐和声进入、独立低音线仍各自创作。

长笛或 Celesta 在乐句结束和高潮展开处提供逐级上行的五声音阶高音回应。三首作品保留不同的主奏身份和节奏语法：竖琴保持流动分解，小提琴保持跨小节歌唱，钢琴保持弱起与双手对答；钢琴额外应用相对增益衰减，避免短促起音长期压过弦乐支撑。

音高仍严格限定为 D、E、F#、A、B。D 主音归属通过 D 低音支点、D–F#–A 和弦、主题落点及最终 D 终止加强；不通过破坏本轮五声音阶约束来强行加入 G 或 C#。

## 音符差异门槛

三套编曲不允许只是同一首曲子的换音色、换力度或少量加音。CI 会读取三份 canonical MIDI，逐对比较三套总谱，并单独比较主奏旋律。

音符事件定义为：**绝对起点（MIDI tick）、MIDI 音高、音符时值（tick）**。力度、音色、轨道名称和 MIDI channel 不参与差异计算；重复音符使用多重集合匹配。

差异率定义为：

`100 × (1 − 两版完全相同音符事件的多重集合交集数量 / 两版较大的音符总数)`

**三组两两比较的总谱差异率和主奏旋律差异率都必须不低于 38.2%。** 低于下限说明作品过于相似；不再设置人为上限，以免限制三套完整独立创作之间合理的差异。该门槛只防止逐音符复制，不能替代作曲实验，也不能证明音乐构思有实质差异。精确数值写入 `build/arrangement_difference.json` 和 GitHub Actions Summary。

## 音轨四分音符覆盖率

覆盖率按 canonical MIDI 中的 note_on 起点计算，而不是按持续音值或音符事件总数计算：

- 按 MIDI 中有音符的乐器轨道顺序排名；master 时间线轨道不参与排名。
- 将整首作品按 PPQ 划分为四分音符时间格。音符的 note_on 起点落在哪个格，该格就算被覆盖；同一格内多个音符只计一次。长音不会顺带覆盖后续拍位。
- 没有任何 note_on 起奏的时间格属于休止，不计入覆盖数。
- 分母由 MIDI 实际时间轴长度和 PPQ 动态推导：`ceil(timeline_ticks / ticks_per_beat)`。48 小节、4/4、PPQ 480 的作品自然得到 192 组，但程序不固定写入 192。
- 第 1–3 条乐器轨道覆盖率必须严格大于 95%；第 4–6 条必须严格大于 80%；第 7 条及以后必须严格大于 60%。
- Actions Summary 和 `arrangement_difference.json` 逐轨记录覆盖组数、动态总组数、百分比、轨道排名和验收结果；任何一轨不达标，构建即失败。

该指标检查的是每条声部在整首作品中的逐拍起奏参与程度；它不把同拍多音重复计数，也不会让一枚长音跨多个拍位刷高覆盖率。

## 音乐源文件与构建

三份 MMD 是唯一的音乐源文件：

- [Harp：compositions/variants/imperial_garden_harp.mmd](compositions/variants/imperial_garden_harp.mmd)
- [Piano：compositions/variants/imperial_garden_piano.mmd](compositions/variants/imperial_garden_piano.mmd)
- [Violin：compositions/variants/imperial_garden_violin.mmd](compositions/variants/imperial_garden_violin.mmd)

原始基线文件 [compositions/imperial_garden.mmd](compositions/imperial_garden.mmd) 保留作为历史参考，不会覆盖本轮三套新作品。

每套 MMD 编译一份 canonical MIDI。两套 SoundFont 都会先逐轨渲染 float32 声部，再按第一轨响度校准并应用 MMD 人工距离增益后求和与母带归一化：

```text
3 份独立 MMD（每条有音符轨道声明 distance_gain_db）
  → 3 份 canonical MIDI
  → 每份 MIDI 分别交给两套 SoundFont：
       ├─ 每条有音符轨道独立渲染为 48 kHz stereo float32 WAV
       ├─ 逐轨测量 LUFS / true peak / RMS / crest factor
       ├─ 应用 \(g_i=(x_1-x_i)+d_i\) 的逐轨增益，float64 求和为 float32 premaster
       ├─ 整曲恒定增益归一化（-20 LUFS / -1 dBFS true-peak ceiling）
       ├─ 最后一次性量化为 16-bit FLAC
       └─ 生成 FFT/STFT、色度图、动态曲线与 stem_mix_report.json
6 份 FLAC → 每份音频 1 次中性 MOSS 盲听 → 6 份报告
```

构建脚本逐轨检查全部有音高音符是否属于 D 大调五声音阶 D、E、F#、A、B，并验证每套作品恰好 48 小节、至少 6 种 GM 乐器及声明的主奏声部。FLAC 使用恒定增益校准，目标为 -20 LUFS，真峰值不超过 -1 dBTP；不使用动态压缩，以保留编曲自身的强弱变化。每份 FLAC 写入并验证音频标签、CC BY-NC-SA 4.0 license URL、响度和时长，然后生成三种 FFT/STFT 频谱图、色度图和 RMS 动态曲线。

### 音源版本与许可

| 音源 | 用途 | 音源许可 | 获取方式 |
|---|---|---|---|
| FluidR3 GM | 基准渲染 | MIT | Ubuntu 的 fluid-soundfont-gm 软件包 |
| MuseScore General 0.2 | 对照渲染 | MIT | 官方 OSUOSL 下载，SHA-256 固定校验 |

MuseScore General 0.2 的 SF2 文件约 216 MB，构建从官方镜像下载并按固定 SHA-256 校验；文件通过 GitHub Actions Cache 缓存，不提交到仓库，也不随 Release 分发。许可及音源作者/样本来源署名见 [licenses/THIRD_PARTY_NOTICES.txt](licenses/THIRD_PARTY_NOTICES.txt)。

SoundFont 本体的许可与使用它渲染出的 FLAC 许可是两个不同层次。MIT 许可继续适用于音源本体；本仓库不会把 SoundFont 本体重新标记为 CC BY-NC-SA。

## 听觉反馈：MOSS 是耳朵，不是编曲决策者

每份 FLAC 都独立交给 MOSS-Music 进行一次中性盲听：

- 3 种编曲 × 2 种音色库 × 1 个固定 seed = **6 份报告**。
- 当前 seed：271828；temperature：0.7。
- MOSS 只接收当前音频和统一的中性听感提示词，不接收 MMD、MIDI、轨道列表、乐器清单、段落标记、调性、速度、编曲版本名称或创作意图。
- MOSS 描述第一印象、氛围、突出的声音与音色、流动感、层次变化和结尾印象；不猜测乐理参数、不提出修改方案、不做质量评分。
- GPT 负责判断报告是否与实际音频、MMD、MIDI、FFT/STFT、色度图和动态曲线相符，再决定是否修改。
- 一次盲听用于初步筛查，不将同一模型的重复采样伪装成独立听众。只有音源之间出现实质性矛盾时，才追加采样。

MOSS 使用 HOT-Step CPP v1.6.0。默认 Actions CPU 路径使用 Q4_K_M 语言模型和 F16 音频塔。

## GitHub Actions Summary

Actions 的 Summary 是本实验的主要可读报告入口，不要求先下载 Artifact 才能理解结果。Summary 包含：

1. 实验提交 SHA、三套编曲、两种音色库和固定随机种子。
2. 六个渲染条件各自的构建检查，标题明确标记版本和 SoundFont。
3. 三组两两总谱差异率、主奏旋律差异率及 不低于 38.2% 的差异验收结果；同时展示各轨道音符数与每个渲染条件的逐轨 LUFS、true peak、crest factor 和相对增益。
4. 每份 MOSS 报告的独立标题与轮内编号 **01/06–06/06**，例如 **Harp / FluidR3 GM / seed 271828**。
5. 每份报告的版本、音色库、随机种子、输入 FLAC 文件名与 SHA-256、状态、模型和运行环境。
6. **6 份 MOSS 实际生成的完整听感正文**。
7. Release 地址、9 份音乐资产的组成、Artifact 内容和中间文件排除情况。

即使 Artifact 过期、下载失败或用户不下载，仍可直接在 Actions Summary 中逐份阅读和比较全部盲听报告。

## Release：FLAC 与 MIDI 分别提供

每次六份 FLAC 全部构建、验收成功后，工作流创建一个按源码提交固定的 GitHub Release：

- Git tag：`audio-<12位commit SHA>`
- 6 份独立 FLAC：每种编曲分别提供 FluidR3 GM 和 MuseScore General 0.2 两个版本。
- 3 份独立 MIDI：每种编曲一份 canonical MIDI，与该编曲的两份 FLAC 配套。
- `AUDIO-CC-BY-NC-SA-4.0.txt`：FLAC 音频许可说明。
- `THIRD_PARTY_NOTICES.txt`：SoundFont 第三方声明。

文件命名：

| 类型 | 命名模式 |
|---|---|
| MIDI | imperial-garden-<variant>-<12位commit SHA>.mid |
| FluidR3 FLAC | imperial-garden-<variant>-fluidr3-<12位commit SHA>.flac |
| MuseScore FLAC | imperial-garden-<variant>-musescore-general-<12位commit SHA>.flac |

其中 variant 为 harp、piano 或 violin。同一编曲的两份 FLAC 共用相同 MIDI。九份 MIDI/FLAC 文件作为独立 Release 资产上传，**不把 FLAC 或 MIDI 打包进 ZIP**。

**许可范围必须区分：**随附的 CC BY-NC-SA 4.0 音频许可声明只适用于 Release 中的 FLAC，不自动扩展到 MMD、MIDI、构建代码或 SoundFont 本体。

Release 在六份渲染和音符差异验收均成功后发布；后续 MOSS 盲听失败不会撤销已经成功发布的 FLAC/MIDI。

## 实验分析 Artifact：只保留诊断材料

Actions Artifact 与音频 Release 分离。Artifact 不包含六份 FLAC，也不包含任何临时 WAV。

Artifact 保留：

- 6 份 music_review.md 和 6 份 music_review.json，目录按编曲、音色库和 seed 区分。
- 6 份构建 report.json、6 份 build.log。
- 1 份 arrangement_difference.json，记录总谱与主奏旋律的逐对差异。
- 6 份 stem_mix_report.json，记录分轨响度、第一轨校准补偿、人工距离增益、实际增益、true peak、RMS、crest factor 与声像。
- 6 组 FFT/STFT 频谱图、色度图、动态曲线和对应 FFT JSON。
- 3 份 canonical MIDI 和 3 份实验 MMD 源文件。
- FLAC 许可说明和第三方声明。

Artifact 明确排除：6 份 FLAC、Float32 渲染 WAV、6 份临时 MOSS PCM16 WAV、重复文件、模型权重和 SoundFont。Artifact 保留期为 30 天。

## 工作流触发与失败处理

- main 分支上的 MMD、构建脚本、依赖、许可文件或工作流变更会触发完整实验。
- PR 分支不会触发这条 main push 工作流；合并到 main 后才构建。
- 三组完整编曲与主奏旋律的两两差异必须全部处于 不低于 38.2%，并且三套总谱的全部音符均须通过 D 大调五声音阶检查，否则在发布前失败。
- 六份 FLAC 和三份 MIDI 通过验证后发布不可变 Release。
- MOSS 对每份音频运行一次；即使某次盲听失败，工作流仍会尝试上传已经生成的诊断 Artifact，Summary 会标记失败项。
- Summary 始终写入实验设计、逐份听感正文、构建结果、差异验收、Release 地址和 Artifact 内容说明。

## 本地构建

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
python scripts/validate_arrangements.py --build-dir build --min-difference 38.2 --max-difference 61.8
```
