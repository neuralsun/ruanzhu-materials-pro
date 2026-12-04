# 架构图与流程图规范（黑白灰，打印友好）

说明书中至少 1 张**总体架构图**（第 2 章）+ 按需**核心流程图**（第 5 章）。
图只画已实现的东西：模块名、数据流都必须在源码里找得到，不画规划中的功能。

## 视觉规范

| 项目 | 要求 |
|---|---|
| 底色 | 纯白 `#FFFFFF`，无渐变无纹理 |
| 文字 | 纯黑 `#000000`（辅助说明可深灰 `#444`），中文黑体/微软雅黑，西文 Times New Roman |
| 线框 | 黑色 1-1.5px 实线；层次区分用浅灰填充（`#F2F2F2` / `#E8E8E8`），**不用彩色** |
| 连接线 | 直线或直角折线 + 标准单向箭头；禁止弧形、双线、燕尾、曲线、彩色/装饰箭头 |
| 布局 | 流程图自上而下（首选）或自左向右；架构图按层横向分带；连线不得交叉 |
| 尺寸 | 宽 900-1200px，高度按内容；转 PNG 后文字清晰不糊 |

> 树状图（层次信息）用浅蓝单色系，见 `tree-diagram-spec.md`；本文件的架构图/流程图保持黑白灰，
> 因为这两类图信息密度高，上色会压掉文字。

## 总体架构图

- 横向分带：用户入口层 → 界面层 → 业务服务层 → 数据/存储层（按实际分层，不要硬套四层）。
- 每框写**真实模块名**（与源码包名、菜单名或页签名一致），不写"模块 A/B"。
- 层间用单向下箭头表示调用/数据流方向；双向调用要单独画两条。

## 核心流程图

- 覆盖完整闭环：入口 → 输入 → 校验 → 处理 → 存储 → 结果反馈。
- 判断分支用菱形 + 「是 / 否」黑字小标；异常路径要画出来（这是审查员看"你到底有没有写代码"的地方）。
- 节点文字动词开头，措辞与正文操作步骤一致。

## HTML 绘制要点

```html
<div style="background:#fff;padding:24px;font-family:'Microsoft YaHei'">
  <!-- 层带：浅灰底 + 黑边框 -->
  <div style="border:1.5px solid #000;background:#F7F7F7;padding:12px;text-align:center">
    <div style="display:inline-block;border:1px solid #000;background:#fff;
                padding:6px 18px;margin:6px">{模块名}</div>
  </div>
  <!-- 连接：竖直黑线 + 单向箭头 -->
  <div style="text-align:center;font-size:16px;color:#000;line-height:1">▼</div>
</div>
```

- 箭头用 `▼`/`▶` 字符或 CSS 三角形（border 画），不用图标字体、不用彩色图标。
- 生成 `figure_N.html` 后与界面截图同流程转 PNG：
  `chrome --headless --screenshot=figure_N.png --window-size=1400,900 figure_N.html`。
- 完整可改模板见 `assets/architecture-template.html`。

## 与正文的一致性

- 图中每个模块/步骤在正文有对应描述；正文提到的模块在图里可见。
- 图题格式与其他图一致：`**图 N** 系统总体架构图`，黑色居中。
- 图号纳入全文连续编号。
