# 源事实 正文与状态图联合核对

用于已获授权成稿或审查的范围。先审[可见范围合同](visible-demo-scope.md)，仅从 included 正常入口、实际界面及可用模板／事件独立建立来源清单，再映射实际PRD；不要从已写PRD反推期望清单。原有 `surface_coverage_audit.py` 继续检查声明结构，本工具读取源码、payload、Word、原图、局部图和实际嵌图，不能替代独立发现及语义复核。

## 阶段范围

用户只要源规则或截图任务计划时，不运行要求Word及图片的实物完成门槛，不擅自进入后续制作。可用同一controlId/stateId登记源分支和任务；captureIds暂为空数组，实际原图／裁图路径和verified审核记录尚不存在时不填造。

例如计划记录可另附 captureTasks 数组：[{"stateId":"S-EMPTY","status":"planned","trigger":"实际已定义的触发动作","expectedVisible":"该状态可区分的真实画面"}]。此字段是任务计划，不是已取得的capture证据，工具不会用它替代截图。开始采集后保持同一stateId，在实际captures索引填真实文件及审核记录，并回填captureIds，再运行联合实物核验。没有图或Word的阶段不报告overallComplete通过。

界面或退出行为来自组件库默认时，先检查显式绑定；有需要且在本轮范围内再查实际依赖版本或运行核验。未查清的默认行为记verificationId，不能按经验补规则，也不转换为人工业务待答。

## 调用

```text
python scripts/joint_coverage_audit.py inventory.json --payload prd.json --docx prd.docx --captures captures.json --out audit.json
```

不写回输入。仅报告通过时退出码为0；旧联合工具中纳入范围内部的缺项、业务待决、核验受阻及取证excluded均退出1；范围账本的excluded已经由前置project分离，不送入旧工具，也不因此令included范围必然失败。输出 `validationPassed` 只表示声明及实物检查没有发现错误；`overallComplete` 与 `passed` 还要求本次所有状态均有实际完整覆盖。不得把前者说成完整。完整仅针对本次独立枚举的included范围；不是全源码、全路由或整产品已验收。

## 旧联合工具的输入结构 v1

本节保留旧联合工具唯一输入schema，必须先用 `python scripts/visible_scope_audit.py project 范围.json --kind joint --input 内部清单.json --output 纳入清单_YYMMDD_HHmm.json --out 投影报告_YYMMDD_HHmm.json` 生成独立输入；投影保留账本、输入输出SHA及省略身份，旧脚本不改。inventory至少包含非空 `controls`、`facts`。状态ID全局唯一，事实和状态双向引用。

```json
{
  "scope": "基线、范围和入口",
  "sourceInventoryReview": {
    "reviewer": "实际复核者",
    "method": "在已审included正常界面闭包内，从源独立枚举及复查的实际方式；排除与未核实证据另留范围账本"
  },
  "controls": [
    {
      "id": "C-START",
      "states": [
        {
          "id": "S-EMPTY",
          "reachability": "reachable",
          "disposition": "documented",
          "visibleChange": true,
          "factIds": ["F-DISABLED"],
          "captureIds": ["CAP-EMPTY"],
          "exclusiveWith": ["S-READY"]
        },
        {
          "id": "S-READY",
          "reachability": "reachable",
          "disposition": "documented",
          "visibleChange": true,
          "factIds": ["F-LABEL"],
          "captureIds": ["CAP-READY"],
          "exclusiveWith": ["S-EMPTY"]
        }
      ]
    }
  ],
  "facts": [
    {
      "id": "F-DISABLED",
      "controlId": "C-START",
      "stateIds": ["S-EMPTY"],
      "disposition": "documented",
      "source": [
        {
          "path": "真实源文件路径",
          "sha256": "真实文件64位小写SHA256",
          "startLine": 1,
          "endLine": 2,
          "exactText": "该行段中的实际原文片段"
        }
      ],
      "ruleBindings": [
        {
          "itemId": "实际payload规则ID",
          "expectedText": "实际完整规则文本",
          "moduleId": "M05"
        }
      ]
    }
  ]
}
```

示例省略第二个事实，仅展示字段；实际included清单的每个ID都要有效，不能直接把示例当成可通过输入。每条事实的来源行段及片段真实存在，但这只能定位依据，仍需逐条判断是否支持正文中的条件、动作、结果和范围。

- `source` 必须为非空对象数组。读取真实UTF-8文件、核对SHA、有效行段，以及 `exactText` 在该行段中逐字符存在。相对路径以inventory所在目录为基准；建议用绝对路径。
- `ruleBindings` 读取实际payload的 `chapters/pages/modules/groups/items`，校验 `itemId` 和完整 `expectedText`。每项必须给 `moduleId` 或 `wordAnchor`。`moduleId` 与实际payload模块一致，旧默认可定位Word中的 `module_M05` 等书签；本版构建器采用哈希稳定书签，应从实际图文ledger读取对应模块行书签并显式填 `wordAnchor`，不得猜书签或写回旧工具。书签必须位于所属表格行。
- Word必须在该书签所在行中包含完整原生段落。别处出现相同“点击取消”等短句不算该模块已写。当前工具只支持这种有表格行书签的Word；其他模板须先明确定位合同，再适配，不降级为全Word关键词查找。
- 每个已纳入控件列出源码实际存在且经正常路径可展示的各状态，包括默认、可用/不可用、选中/未选、处理中、结果、展开/收起等适用分支。不虚构未实现状态，不穷举只改变样例值但没有规则或可见差异的组合。
- `exclusiveWith` 列同一控件不能同时成立且有不同可见结果的状态。任一方向声明即检查两者不得复用同一静态原图。此关系须从源条件判断，工具不自动推断。

## 截图索引

captures.json顶层为 `captures` 数组。每项结构如下，真实索引逐图给实际值。

```json
{
  "captures": [
    {
      "id": "CAP-EMPTY",
      "stateIds": ["S-EMPTY"],
      "figureId": "D05A",
      "raw": {"path": "原图路径", "sha256": "真实原图SHA256"},
      "crop": {"path": "局部图路径", "sha256": "真实局部图SHA256"},
      "review": {
        "status": "verified",
        "reviewer": "实际目视复核者",
        "rawSha256": "真实原图SHA256",
        "cropSha256": "真实局部图SHA256",
        "verifiedStateIds": ["S-EMPTY"]
      },
      "word": {
        "mediaPart": "word/media/实际部件.png",
        "captionText": "该图片所在原生段落中的实际图注片段",
        "moduleId": "M05",
        "use": "crop"
      }
    }
  ]
}
```

原图和局部图均须读取真实PNG或JPEG、核对SHA与非零尺寸；不能只登记文件名。`review`必须是实际目视后记录，绑定这两份图的当前指纹和已确认状态。不得批量自动填verified。

`word.mediaPart`必须真实存在，字节与 `use` 指定的raw/crop一致。脚本还读取实际关系，要求图像和 `captionText` 出现在 `moduleId` 所定位表格行的同一段落；自定义表内定位可用 `word.anchor`。文件虽在Word包内但没放进该位置，或图注和关系错位，均失败。

Word原生裁剪时，`use`填raw，并声明 `word.srcRect` 的完整 `l/t/r/b` 四个整数（OOXML单位0—100000），例如 `{"l":53250,"t":23000,"r":12750,"b":16556}`。脚本核对实际 `a:srcRect`；未声明则要求没有有效原生裁剪。此时另填 `review.wordCropReviewed: true`，表示实际查看了Word中的裁剪结果。裁剪矩形与hash匹配仍不能证明重点清晰，实际图片内容及最终裁剪必须目视。

## 无可见变化 受阻与排除

- 已纳入且默认有不同可见结果、经正常路径可展示的状态必须 `disposition: documented`、`visibleChange: true`，关联事实、实际规则及已核对截图。没拍到就留缺口，不能改成不可达或不适用。
- 状态确实不产生新的可见差异时，`visibleChange: false`，填写具体 `reason`、同控件的 `sharesVisualWith: ["另一状态ID"]`；引用的状态须已文档化且有截图。仍保留独立事实和规则；不将隐藏副作用凭共享截图说成运行验证。
- `blocked_rule` 填 `reason` 和真实 `decisionId`；表示仍需业务决定。
- `blocked_verification` 填 `reason` 和 `verificationId`；表示证据或运行核验受阻。不得计入用户业务待答数量。
- 旧取证 `excluded` 仅用于included投影内 `reachability: unreachable`，仍填来源事实和具体理由；工具单列它并保持overallComplete=false。范围账本的excluded则表示不属于正常展示闭包，在project时明确省略，不要求正文、图或人工问题；两者不能混用。不能把已纳入正常可达状态改为“不适用”掩盖缺图。
- 被阻塞事实若没有可成文结果，填相同 `disposition`，可不填ruleBindings；已知部分另拆有依据的documented事实，不能补造目标。

## 核验边界

工具不会扫描全源、自动发现遗漏状态或识别图中按钮颜色、文案和禁用效果。先确认sourceInventoryReview复核的是已纳入正常闭包，而非路由全集；范围excluded／unverified来源单列。独立 included 来源枚举的完整性、源到正文语义、图中状态、裁剪重点与可读性继续实际复核。报告同时列出已文档化、业务待决、待核验、排除与失败数量，不能用检查脚本通过替代用户验收。


## 独立 sourceIds/sourceFacts 模型合同的替代实现

`source_bindings_audit.py` 用于本Skill当前构建器模型：章、页面、递归modules、groups/items，以及公共定义和sharedRefs。旧 `joint_coverage_audit.py` 仅支持它自己声明的v1输入及定位方式，不能强行套新递归结构或把引用伪造成重复规则；应使用当前实物结构与来源绑定合同。实体声明 `sourceIds`，独立来源文件顶层为 `sourceFacts`。这与前述 `joint_coverage_audit.py` 的 v1 `controls/states/facts/ruleBindings` 合同是两种真实输入，不能混用。保留旧联合工具用于原有控件状态清单；不得将规则伪装成控件或状态，也不得为调用旧工具构造虚假的状态清单。

```text
PYTHONDONTWRITEBYTECODE=1 python scripts/source_bindings_audit.py --model model.json --source-facts source-facts.json --docx actual.docx --image-ledger image-ledger.json --out 来源到Word映射审核.json
```

`--out` 的实际输出名自动追加本次完成时的 Asia/Shanghai `_YYMMDD_HHmm`，同分钟同名输出追加序号，禁止覆盖。命令回传实际报告路径；不改写任何输入。

独立来源合同示例：

```json
{
  "sourceFacts": [
    {
      "id": "SRC_LOGIN_ACTION",
      "source": [
        {
          "path": "真实源文件路径",
          "sha256": "真实文件64位小写SHA256",
          "startLine": 10,
          "endLine": 12,
          "exactText": "这段原文必须逐字符存在于声明行段"
        }
      ]
    }
  ]
}
```

- 标题及每个chapter、page、递归module、group、item、figure和公共引用均给出非空、不重复 `sourceIds`，每个ID必须存在于独立 `sourceFacts`。相对源文件路径以来源事实文件所在目录为准。
- 工具读取全部来源事实的实际UTF-8文件，逐条核文件SHA、有效行段、该行段中的精确片段；它不以账本自身声明代替真实文件。未映射的 `sourceFacts` 原样单列保留，允许作为证据存证，不为消除数量而强写正文。
- 工具复用 `docx_structure_contract_audit.audit`，实读Word正文、书签、原生列表和实际媒体关系，核模型到Word的完整文字、父子层级、逐层组成、图覆盖声明、公共引用及真实表格行，拒绝嵌套表和不匹配图注。再逐实体核实际书签及图片placement的 `sourceIds` 与模型一致，核图账本声明的模型/Word内容与本次输入的实际SHA一致，并核原图/使用图文件SHA。
- 报告记录本次实际模型、sourceFacts文件、Word、图账本的SHA，以及来源文件指纹；输入在核验期间变化会失败。`sourceBindingPassed` 表示来源定位及引用核验通过，`wordBindingPassed` 表示实物结构绑定通过，`declaredMappingPassed` 表示账本与模型、Word及图片的声明映射一致。三个标记均通过时仅表示本合同已核验。
- `sourceBindingPassed` **不证明** 来源片段在语义上支持正文；`wordBindingPassed` **不证明** 截图表达了状态；本工具**不证明**控件状态穷尽、互斥、隐藏内容过滤、运行结果、截图重点或排版验收。产品语言、公共误合并、来源语义和overviewCoverage图中实际位置逐项人工复核，截图及Word渲染继续独立review；本版继续另运行 `visible_scope_audit.py` 检查范围身份与排除污染。
- 本工具固定报告 `overallComplete: false`、`completionStatus: not_assessed_by_this_tool`。0.3.4 当前模型必须另运行含根归属门槛的[独立覆盖工具](independent-coverage.md)，将独立源容器/状态/后果映射到实文实图，不能用此替代来源绑定工具免掉状态门槛。本轮是否完整必须另结合独立状态清单的实际缺口、真实运行限制、来源语义、图review和用户验收判断，不因这三个标记通过就改成完整；独立状态清单中的未核验内容继续保留。
