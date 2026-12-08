# Blender Drill Template

Blenderで選択したメッシュを正投影し、穴あけ位置決めに使うA4原寸SVG型紙を出力するアドオンです。

## 必要なもの

- Blender 4.2以降（5.x 含む）
- Freestyle SVG Exporter 拡張

Freestyle SVG Exporter は Blender 拡張サイトからインストールして有効にしてください: [Freestyle SVG Exporter](https://extensions.blender.org/add-ons/freestyle-svg-exporter/)。この拡張はBlender 4.2 LTS以降に対応しています。

## インストール

1. `drill_template.py` をダウンロードします。
2. Blenderの Preferences（設定）→ Add-ons → Install from Disk から `.py` ファイルを選びます。
3. `Drill Template` を有効にします。
4. Freestyle SVG Exporter 拡張もインストール・有効化されていることを確認します。

## 使い方
<img src="panel_img.png">

1. 型紙にするメッシュを選択します。複数選択した場合はアクティブなメッシュだけが対象です。
2. 3Dビューポートで `N` キーを押し、`Drill Template` タブを開きます。
3. Top / Bottom / Front / Back / Left / Right から投影方向を選びます。
4. A4の縦・横と、50 mm確認線の有無を設定します。縮尺は常に1:1、線幅は0.25 mmです。
5. `Export SVG` を押し、保存先を選びます。部品や方向ごとに、必要な回数だけ出力を繰り返してください。
6. SVGを印刷するときは、印刷倍率を100%または実際のサイズに設定し、「用紙に合わせる」などの自動縮小を無効にします。確認線を印刷した場合は定規で50 mmであることを確かめます。

投影した形状がA4に収まらない場合、アドオンは縮小せず警告して出力を中止します。分割印刷は初期版の対象外です。

## 単位について

寸法はワールド座標のBlender単位とシーンの `Unit Scale` からmmへ換算します。単位系が「なし」の場合は `Unit Scale` をメートル基準として扱います。

## 開発・確認

設計は [`docs/superpowers/specs/2026-12-07-blender-drill-template-design.md`](docs/superpowers/specs/2026-12-07-blender-drill-template-design.md)、実装順と確認項目は [`docs/implementation-plan.md`](docs/implementation-plan.md)、作業ルールは [`AGENTS.md`](AGENTS.md) を参照してください。

BlenderおよびFreestyle SVG Exporterの組み合わせで、穴の輪郭と下面図の向きを確認してください。SVGに含まれる50 mm線の実測も、実プリンターの倍率を含めた最終確認に使います。
