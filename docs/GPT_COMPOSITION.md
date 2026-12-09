# GPT 音乐创作约定

本仓库将 MIDI Markdown（MMD）作为唯一的音乐源文件。GPT 直接编辑 `.mmd`，Python 工具链负责验证、编译、渲染和检查。MIDI 与 FLAC 都是可再生成的构建产物。编译由 `scripts/mmd_compiler.py` 完成：它调用上游解析器和事件展开器，并将每个 AST Track 转成独立的 MIDI Track。上游 0.1.0 CLI 的编译/统计路径存在 Track dataclass 与字典接口不匹配的问题，所以这里只使用 `mmdc validate` 做语法校验。

## 编辑原则

1. **先读完整作品，再改局部。** 保留既有主题、段落关系、配器和动机；每次修改应明确目标。
2. **按轨道组织。** 使用独立的 `@track name channel=N` 表示乐器声部。每个通道保持一个明确的主要乐器。
3. **按小节定位。** 优先使用 `[小节.拍.刻]`，本仓库 PPQ 为 480，4/4 拍中一拍为 480 ticks。
4. **把结构写进注释和 Marker。** 段落名称、情绪、动机变化写在注释、`marker` 和 `text` 事件中。
5. **人类可读优先。** 使用音名（如 `D4`、`F#5`）而非 MIDI 数字；使用适度的注释说明和声与配器意图。
6. **局部修改，不无故重写。** 改副歌旋律时，尽量不触碰其他轨道；改配器时，保留旋律与节奏结构。
7. **渲染后再判断。** 文本和乐理检查不能代替实际音频。每次实质性修改都应重新编译并渲染。

## MMD 常用写法

### 文档头

```yaml
---
title: "Composition title"
description: "Short musical intent"
midi_format: 1
ppq: 480
tempo: 66
time_signature: [4, 4]
---
```

### 轨道与乐器

```text
@track flute channel=1
[1.1.0]
- program_change 1.73
- cc 1.7.88
- note_on 1.D5 72 1.5b
[1.3.0]
- note_on 1.A4 66 0.8b
```

MIDI Program Change 使用 General MIDI 的 0–127 程序编号。音符使用 C-1 至 G9 的音名或 MIDI 音符号。MMD 通道写法为 1–16。

### 同时发声的和弦

```text
[1.1.0]
- note_on 3.D3 40 4b
[@]
- note_on 3.A3 38 4b
[@]
- note_on 3.F#4 36 4b
```

`[@]` 表示与前一个事件在同一时间执行。

### 常见事件

```text
- tempo 66
- time_signature 4/4
- key_signature D
- program_change 1.73
- note_on 1.D5 72 1b
- cc 1.7.90
- cc 1.10.64
- pitch_bend 1.8192
- marker "Chorus"
- text "Melody returns in a quieter register"
```

MMD 规范覆盖音符、Program Change、Control Change、Pitch Bend、Aftertouch、系统消息和 MIDI Meta Events。请优先使用其现有语法；只有真实作品需要、且上游语法无法合理表达时，才考虑本仓库扩展。

## 作品设计建议

### 结构

长篇作品使用可辨识的段落：引子、主题、发展、再现、尾声。每段应当通过旋律动机、音区、织体或动态形成联系，而不是只靠 Marker 命名。

### 旋律

- 先写可哼唱的短动机，再发展、变奏和回归。
- 音域应服务于乐器音色；长笛主旋律避免持续停留在极端音区。
- 以长音、停顿和少量装饰音形成呼吸感。
- 让乐句具有起点、延续和收束，避免随机音符堆积。

### 和声

- 低声部保持克制，避免持续堆叠过低的根音。
- 通过共同音、级进和适度转位连接和弦。
- 让旋律与和弦共同决定调式色彩，避免单纯重复同一三和弦。

### 配器与动态

- 不同轨道应具有不同的音域、节奏密度与功能。
- 伴奏的节奏密度应低于主旋律的注意力优先级。
- 使用 CC 7（Volume）、CC 11（Expression）、CC 10（Pan）、CC 91（Reverb Send）等控制器时，注意数值范围均为 0–127。
- Velocity 不等同于总音量；它会影响不同 SoundFont 的音色与力度层。

### 渲染核验

检查以下内容：
- MIDI 是否能正常解析，是否包含预期轨道、音符和时长。
- FLAC 是否生成，编码、采样率、声道数和时长是否合理。
- 是否有明显的断音、重叠、爆音、过密织体或不自然的音域跳跃。
- 是否能听出段落、主题和收束，而不只是事件数量充足。

## 本仓库的首曲配置

《御苑闲庭》采用 66 BPM、4/4、D 大调五声音阶取向，目标时长约 87 秒。配器为长笛（GM 73）、古筝音色（GM 107）、弦乐合奏（GM 48）和竖琴（GM 46）。这些是 General MIDI 音色映射，不代表真实民族乐器采样。
