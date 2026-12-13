# MedChemSkills

**化学・生命科学の研究に使える AI スキル集**

[English](README.md) | [简体中文](README.zh-CN.md) | 日本語

AI が論文の選別、スペクトル集の作成、NMR・活性データの整理、化学構造や研究用図版の作成を支援します。

[構造活性相関の解析例](docs/examples/sar/README.md)で、同じ置換が骨格や標的によってどう異なるかを確認できます。

[JMC 論文の読解例](docs/examples/journal-review.md)と[模擬データで作るスペクトル集](docs/examples/README.md)をご覧ください。

**スキル（skill）**は、AI に渡す作業手順と道具のセットです。インストールしたら、普段の言葉で作業を頼めます。

## PyMOL の作例

| タンパク質キナーゼ · ATP | EGFR · エルロチニブ |
| --- | --- |
| [![タンパク質キナーゼ · ATP](docs/gallery/1atp/preview.jpg)](docs/gallery/1atp/README.md) | [![EGFR · エルロチニブ](docs/gallery/1m17/preview.jpg)](docs/gallery/1m17/README.md) |
| **マウス c-Abl · イマチニブ** | **VHL · MZ1 · BRD4 第2ブロモドメイン** |
| [![マウス c-Abl · イマチニブ](docs/gallery/1iep/preview.jpg)](docs/gallery/1iep/README.md) | [![VHL · MZ1 · BRD4 第2ブロモドメイン](docs/gallery/5t35/preview.jpg)](docs/gallery/5t35/README.md) |

[全4例を見る：ATP、EGFR、Abl、VHL 三者複合体](docs/gallery/README.md) · [リガンド相互作用：文献の結合と幾何学的な候補を比較](docs/gallery/contacts/README.md)

## 何ができる？

| スキル | 用途 |
| --- | --- |
| [構造活性相関](skills/medchem-sar-analysis/SKILL.md) | 構造と実測値から比較できる化合物のペアを探し、反例の確認、仮説の検討、設計過程の振り返りを行います。 |
| [論文セミナー](skills/medchem-journal-seminar/SKILL.md) | 期間と研究テーマで論文を選び、図表を確認して輪読会の資料をまとめます。 |
| [スペクトル集](skills/spectrum-atlas/SKILL.md) | 確認済みの画像を Word に配置し、見出し、順序、重複、切り抜きを点検します。 |
| [NMR データの整理](skills/nmr-processing/SKILL.md) | NMR ファイルの検索、Mnova スペクトルの書き出し、処理や確認の補助。 |
| [IC50 データの整理](skills/prism-ic50-analysis/SKILL.md) | Prism データの抽出、既存のフィッティング結果の整理、確認済み IC50 値の集計。 |
| [化合物の特性評価データの整理](skills/characterization-curation/SKILL.md) | NMR・IR・HRMS・HPLC の情報をまとめ、出典と不足項目を整理。 |
| [化学構造・反応式の作図](skills/chemdraw-ole/SKILL.md) | ChemDraw で作図し、編集可能な構造を Word に配置。 |
| [研究用図版のチェック](skills/scientific-figure-format/SKILL.md) | ラベル、文字サイズ、レイアウト、図中の対応関係を確認。 |
| [Illustrator での図版作成](skills/illustrator-scientific-figure/SKILL.md) | 編集可能な研究用図版の組み立て、修正、書き出し。 |
| [PyMOL 構造図](skills/pymol-figure/SKILL.md) | タンパク質とリガンドの全体図、結合部位の拡大図、編集可能なシーンを作成。 |

## インストール方法

パソコン上のファイルを読み、プログラムを実行できる AI アシスタントに、次の文章をコピーして送ってください。

```text
このリポジトリの研究用スキルをインストールして：
https://github.com/ESRShbb/MedChemSkills

今使っている AI ツールに合った場所に配置して。
各スキルのスクリプトと参考ファイルも含めて、何をインストールしたか教えて。
```

「NMR のスキルだけ入れて」のように、必要なものだけ指定することもできます。手動での手順は[インストールガイド](INSTALLATION.md#日本語)をご覧ください。

## インストール後の使い方

ファイルの場所を伝えて、普段の言葉で頼みます。

- この系列で活性が向上する置換を調べて、重要な反例と元データの行も示して。
- JMC の一週間分の論文から結合選択性を扱ったものを選んで。
- このスペクトルを化合物順に Word に並べて、重複を教えて。
- 「この Mnova ファイルのプロトンと炭素のスペクトルを画像にして。」
- 「この Prism ファイルの IC50 の結果をまとめて。」
- 「これらの化合物の特性評価データを表にして、足りない項目を教えて。」
- 「ChemDraw でこの反応式を描いて、後で編集できるように Word に入れて。」
- 「この図のラベルとレイアウトを見て、直す箇所を教えて。」
- 「Illustrator でこれらのパネルを並べて、編集用ファイルと PDF を保存して。」
- “このリガンドの位置を全体図と拡大図で示し、編集可能な PyMOL セッションも保存して。”

## 必要なもの

- パソコン上のファイルやプログラムを扱える AI アシスタント。このようなツールを、ここではエージェントと呼びます。
- 作業に使うソフト。Mnova、Prism、ChemDraw、Word、Illustrator などは別途インストールし、有効なライセンスを用意してください。付属のソフト操作用ツールは主に Windows 向けです。構造図にはオープンソース版 PyMOL を使用できます。

必要なソフトだけ用意すれば使えます。Python などの設定は、AI に[インストールガイド](INSTALLATION.md#日本語)を読ませて進められます。

[開発ガイド](DEVELOPMENT.md)（英語） · [第三者製品に関する注記](THIRD_PARTY_NOTICES.md)（英語） · [MIT ライセンス](LICENSE)
