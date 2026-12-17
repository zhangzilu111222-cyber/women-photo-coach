# v0.6 输出格式

先判定能否用原图标住脚底，再决定输出。普通用户先看实际生成的参考图，再看参数；程序调用返回 JSON，调用方按计划渲染图片。

| decision.mode | 何时用 | position.subject_anchor | overlay |
|---|---|---|---|
| mark | 同一冻结帧；机位、镜头不变，地面可见且可站 | 原图归一化坐标 {x,y} | 对象 |
| recapture | 更换摄影者的位置、高度、角度、焦段或重新转向取景 | null | null |
| uncertain | 缺照片，或位置和安全看不清 | null | null |

- decision.reason 是判断原因；decision.next_step 给摄影者可执行的一句话。
- position.spot_description 优先用「窗框右侧那块空地」等画面地标；距离无实测依据填 null。
- 坐标是 **纠正 EXIF 旋转后的原图**，左上 (0,0)，右下 (1,1)。不是屏幕、裁切图或下一张照片的坐标；换画面就清除旧标记。
- overlay.style 为 figure 或 anchor。figure 是默认输出，人物只作示意。figure_height_ratio 为 0 到 1 的合理正数；不可靠时设 null，由脚本根据原图高度和可用空间画小号虚线人物。anchor 仅用于无法安全容纳小人或用户指定简化的情况。overlay.crop 可选，例如 {"ratio":"3:4","center_x":0.5,"center_y":0.7}（center_y 省略时为 0.5，向下增大），只代表事后裁切当前帧，不代表改变物理机位。若脚底在取景框外，取消裁切后重试。
- overlay.silhouette 可省略，默认 standing；seated_left / seated_right 表示坐姿面向画面左 / 右。坐姿锚定近侧鞋底，不是座面；人物仅作动作方向示意。只有座面和脚落处都可见、足以说明坐在哪里时才用坐姿。
- 若不能安全确认，不为了画图而猜。文字版 mark 先图后文，只给站位、机位、一项动作与一套拍后色调。recapture/uncertain 有照片时另给 framing 和原图试调配方；旧图不落脚点。
- 有可读照片的三种模式均须返回 iPhone 滤镜建议和理由。filter.app 默认 `iphone-photos`；filter.name 为实际滤镜名称（不套滤镜写「原片」）；filter.strength 为 0–100 的百分比刻度整数或 null（原片时用 null）。filter.adjustments 包含 3–5 个不同的[支持项](iphone-photos.md)，每项是 {control,value}，value 为从归零起算的滑杆整数，不是 EV 或百分比。仅无照片时 filter 可为 null。用户明确只要调色时可单独返回 filter。
- framing 用于有图但不宜标脚底的情形。box 为原图归一化 [左,上,右,下]，代表保留的背景；subject_x 是裁切预览中的人物水平位置，约 0.33 或 0.67。已有人物时可设 show_figure 为 false，保留原有人物。两者均不代表地面坐标。

## 读取绘图结果

以脚本实际返回的 style 为准。请求 figure 时，rendered_height_ratio 给出实际画出的人形占原图高度的比例，只画脚底时为 null。仅在输入高度为 null 时允许缩小示意人形。脚本不会移动脚底。

| 可选的 reason | 如何解释 |
|---|---|
| crop_removed | 取景框会截断人物，已在完整原图上展示 |
| figure_outside_frame | 指定高度的人形超出原图，只标落脚点 |
| figure_too_small | 示意人形太小难以辨认，只标落脚点 |

## 同一张图可标注（示例，不是现场实测）

```json
{
  "version":"0.6",
  "decision":{"mode":"mark","reason":"窗边地面可见，摄影者不用挪动","next_step":"站到窗框右侧的空地，脸稍微朝窗"},
  "position":{"subject_anchor":{"x":0.65,"y":0.83},"spot_description":"窗框右侧空地","distance_from_camera_steps":null},
  "overlay":{"style":"figure","figure_height_ratio":0.48,"crop":null},
  "camera":{"instruction":"手机留在原位，用原镜头拍"},
  "pose":{"instruction":"一只手轻捏包带，视线看窗外"},
  "filter":{"app":"iphone-photos","name":"原片","strength":null,"adjustments":[{"control":"鲜明度","value":12},{"control":"高光","value":-24},{"control":"阴影","value":16},{"control":"暖色调","value":4}],"reason":"压住窗户亮部，同时留住脸部细节"},
  "safety_notes":[]
}
```

## 操场：旧图不落点（示例）

```json
{
  "version":"0.6",
  "decision":{"mode":"recapture","reason":"原图在高处拍，建议从地面取景","next_step":"经允许后走到跑道外侧平地，把镜头朝远山和弯道，拍一张能看到脚下地面的空景"},
  "position":{"subject_anchor":null,"spot_description":null,"distance_from_camera_steps":null},
  "overlay":null,
  "framing":{"box":[0.15,0.12,0.85,0.94],"subject_x":0.65},
  "camera":null,
  "pose":null,
  "filter":{"app":"iphone-photos","name":"原片","strength":null,"adjustments":[{"control":"高光","value":-20},{"control":"阴影","value":15},{"control":"鲜明度","value":10}],"reason":"按当前帧的亮天空和暗地面试调，重拍后再看肤色"},
  "safety_notes":["不要站上石墩或靠近落差边缘"]
}
```
