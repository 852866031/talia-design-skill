# 数据格式

## 4. 数据模型

### 4.1 她的输入（inbox 事件）

```json
{
  "id": "e0042",
  "time": "2026-11-30T03:10:05-05:00",
  "author": "designer",
  "type": "message | request | item_response | param_change | pin_comment | form_answer | fact_edit | plan_upload",
  "text": "…",
  "attachments": ["uploads/…png"],
  "context": { "zone": "I", "card": "c0007", "plan_version": "v003" },
  "payload": { }
}
```

`payload` 按类型不同：

- `request`：模板名和模板要求的字段（见 6.1）。
- `item_response`：`{ "item": "c0007.i3", "response": "agree | disagree | dismiss", "note": "…" }`。
- `param_change`：`{ "param": "headcount", "value": 60 }`。
- `pin_comment`：`{ "x": 4.2, "y": 1.3, "unit": "m", "text": "…" }`，坐标用图的真实单位。
- `form_answer`：问卷卡各题的回答。
- `fact_edit`：`{ "fact": "f012", "value": "…" }`。
- `plan_upload`：`{ "file": "uploads/plan.dxf" }`。

### 4.2 卡片（manifest.json）

```json
{
  "id": "c0007",
  "time": "…",
  "type": "form | regulation | reference_drawing | check | area_table | reply",
  "title": "员工卫浴更衣区：按净宽 10 m × 净深 8 m 排布",
  "in_reply_to": "e0042",
  "status": "current | stale | superseded",
  "superseded_by": null,
  "facts_used": ["f003", "f021", "f022"],
  "plan_version": "v003",
  "params": [
    { "key": "headcount", "label": "同时在岗人数", "value": 60, "kind": "int", "recompute": "agent" }
  ],
  "items": [
    { "id": "i1", "class": "verified", "text": "每个性别 3 个厕位 + 2 个洗手盆", "source": "RSST S-2.1 r.13 附表 IX", "url": "https://…" },
    { "id": "i5", "class": "assumed",  "text": "厕位隔间 0.9 × 1.5 m 为常见值，未对照规范" },
    { "id": "i7", "class": "omitted",  "text": "无障碍卫浴：未能确认是否需要，所以没有画" }
  ],
  "drawing": { "file": "assets/layout.svg", "unit": "m", "scale_note": "按比例" }
}
```

`items` 的 `class` 只有三种：`verified`、`assumed`、`omitted`。页面按这三栏分组显示，每条下面有回应按钮。

`params[].recompute`：`client` 表示前端自己能重算（附一段公式或查表数据），`agent` 表示改了以后要排队让 Claude 重做。

### 4.3 项目事实（facts.json）

```json
{
  "id": "f021",
  "group": "constraints | zones | flows | program | decisions | dismissed | layers | process",
  "label": "卫浴更衣区最大净宽",
  "value": "10 m",
  "source": "designer | verified | assumed | derived",
  "source_note": "2026-11-30 她确认",
  "url": null,
  "updated": "…"
}
```

- `source: designer` 是她说的；`verified` 是 Claude 查到出处的；`assumed` 是假设；`derived` 是从 DXF 算出来的。
- `group: dismissed` 是她明确说不用管的问题。Claude 生成检查卡时必须过滤掉这些。
- 事实被修改后，所有 `facts_used` 包含它的卡片自动变成 `stale`。

### 4.4 平面图版本

每次上传 DXF 生成一个版本：原文件、渲染出的 SVG、`zones.json`（区域代号、轮廓多边形、所属楼层、面积）。版本之间可以对比各区域面积的变化。

---

## 7. 卡片类型

所有类型共用同一个外壳：标题、状态、正文、参数、三栏 items、回应按钮、回复和导出。

| 类型 | 正文内容 | 说明 |
|---|---|---|
| `form` 问卷卡 | 题目和选项 | Claude 向她提问 |
| `regulation` 规范卡 | 要求、数值、条文号、出处链接 | 没查到原文的数值必须标为假设 |
| `reference_drawing` 参照图卡 | 按比例的 SVG 加每处布置的理由 | 明确标注"仅作参照"；图上有尺寸；参照 `reference/staff_10x8_v4_dims.png` 的内容组织 |
| `check` 检查卡 | 问题清单，每条指向图上的位置 | 每条可忽略；过滤掉 `dismissed` 里的 |
| `area_table` 面积表卡 | 各区域面积对照 brief 的指标 | 需要她的图里有房间轮廓，见 9.4 |
| `reply` 普通回复 | 文字 | 用于简短回答 |

---

