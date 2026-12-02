# 交互归组与条件阶段覆盖

本合同自 0.3.3 起处理两类漏写：把内容实例名误作功能模块；公共流程只写默认画面而遗漏条件变化后的阶段。先从本轮可用来源独立调查，再组织作者模型；不能由现有正文或截图目录反推完整性。正常可见范围仍由[范围合同](visible-demo-scope.md)决定。

## 同一功能与不同内容

以入口职责、界面结构、操作、条件和结果判断功能身份。记录标题、题干、书名或日期不同，交互相同的记录归同一模块；正文写字段与通用规则，实例值留证据。只有有依据的行为差异才展开模式或分支，并说明差异，不因名称含“测试”“模拟”等字样另造功能。真实存在的产品分类仍可作为分类字段，不能据分类名称推断专用流程。

独立清单增加 `interactionReview: {status, reviewer, method}` 及 `interactionFamilies`；status 为 verified／pending。每个 family 含 `id/sourceIds/reason/members`；member 含 `id/variation/sourceIds`，variation 为 data_only 或 behavioral。behavioral 另给 `differenceEvidence: {reason, sourceIds}`，指出实际行为差异；语义需人工回源，非空字符串本身不证明差异。

模型以 `interactionFamilyBindings: [{familyId, canonicalOwnerId, members: [{memberId, ownerId}]}]` 绑定正文。canonicalOwnerId 及各 member 的 ownerId 必须是实际 module；canonicalOwnerId 承载公共定义，不能用章或页面总览代替。data_only 成员都归 canonicalOwnerId，不另立模块；behavioral 可归真实差异模块，也可在公共模块内展开。归组不删除有意义的差异或把未核实入口强行视为同构。没有适用的重复实例时可给空数组，review 需说明调查范围与不适用依据。

## 设置条件到完整过程

流程页先按正常打开的状态照录节点原名和有序主线。配置增加的节点另写插入点、何时允许、保存时机和已完成节点后的分支。阶段标题、页面状态和业务结果分别解释，辅以默认画面及运行后的流程。每个节点从可见的原按钮追至生效回调，写点击、对话框实显原文与按钮、校验、取消、确定及进入的下一步。当前界面未绑定的入口不能作为流程前提。复用对话框的实现可能改写标题或由同一调用根据动作显示不同文字，分别实测各真实动作，在各自节点写反馈。独立的发布、同步等区域按实际位置说明。

沿每个实际可见且影响过程的设置或前置条件，追查它改变哪些页面、阶段、可见内容、可操作项及继续／返回结果。只记录设置开关本身不够；公共模块不能由单个默认题面或某一记录代表完整流程。只纳入来源证明存在的阶段和有意义组合，不为所有流程强套准备、播放、结果等通用阶段，也不穷举无意义笛卡尔积。

对已观察分支，正文在所属公共流程下说明条件、阶段内容、有效操作和已证实的结果，配该状态图。纯阶段或设置差异默认以同格多级文字展开；真实独立页面、弹窗或任务职责可作为有来源与 rowBoundary 的子模块，不为阶段名称或数据标题自动拆行。入口处保留各自初始化与返回差异。条件已知而后续未观察时登记待验证，不先写业务规则。截图能证明可见画面及控件，不能单独证明自动跳转、播放完成后行为、时间阈值、循环次数或跨次保存；这些另需连续操作、有效源码或明确业务依据。

独立清单增加 `flowExpectations`，每个 flow 包括：

- `id/sourceIds`；`drivers: [{id, sourceIds, values}]` 记录实际驱动条件与有意义取值。
- `phases: [{id, title, sourceIds}]` 记录本轮来源支持的过程阶段。
- `cases: [{id, phaseId, conditions, disposition, sourceIds, stateIds, reason}]`。conditions 为 `{driverId, value}` 数组；disposition 为 included／unverified／excluded。included 引用真实已纳入状态；未核实或排除说明具体原因。有 drivers 而 conditions 为空时，必须声明 `conditionStatus: unknown|not_applicable` 及非空 `conditionReason`；无驱动条件的静态流程可直接使用空数组。

已看到操作页但未记录进入时设置值，可以登记该可见阶段及 `conditionStatus: unknown`，说明缺少哪项条件证据，并输出 `flow_case_condition_unknown` 的 pending；已观察画面仍可成文。正文仅保留已观察内容及动作，不把空条件解释为任何取值都适用。确实与该条件无关时使用 not_applicable 并给出依据。两者都不自动覆盖未登记的具体设置值。

每个已登记 driver 取值及 phase 都必须由 case 实际覆盖，或在 case 中明确待验证／排除及原因；不得删掉难采集项缩小分母。此规则检查已冻结清单，仍需人工发现未登记条件与阶段。范围外隐藏内容不因登记排除原因进入正文或确认页。

模型以 `flowBindings: [{flowId, ownerId, cases: [{caseId, itemIds}]}]` 绑定公共正文；ownerId 须为实际 module。included case 需要对应已纳入源 state 和具体正文 item；图片存在但公共正文无说明仍为缺口。unverified 不绑定已实现规则，保持 pending；纯待观察项不转为用户必须决定的规则。先核每个 item 属于该公共 module 或其有独立呈现依据的子模块，再核实际 Word 中该 item 位于自身模块的需求详情格。后代模块必须有独立 row 绑定与 rowBoundary；不能把公共 owner 抬为章或页面，或用未声明的子模块掩盖内容拆散。状态图的位置、指纹和内容继续由原有独立覆盖门槛与目视复核承担。无适用流程可给空数组，并在 interactionReview 说明理由。

## 执行与验收

```text
python scripts/interaction_coverage_audit.py 独立清单.json --model 当前模型.json --docx 当前Word.docx --out 本轮核验目录/交互归组与阶段覆盖核验_YYMMDD_HHmm.json
```

建模时可省略 docx；交付必须核实际 Word。与根归属、呈现正文、原有状态及后果审核同时执行，不以任何一项替代其他项。review 仅在实际回源核实后填 verified；存在未验证分支时如实保留 pending，不用整体通过覆盖证据边界。

针对性回归应覆盖：同构实例共享模块的正例；仅改内容标题就拆模块的反例；真实差异保留；设置不同取值及过程阶段有正文／图绑定；遗漏一个值或阶段、只有图无文字、绑定到错误 owner、把公共 owner 抬为章／页面、无依据拆成后代模块、空条件没有明确说明、用未验证状态充已实现的反例；另保留“画面已观察但条件未知”的诚实记录，不能将它扩写为全取值适用。最后实际阅读同一公共模块，核条件与过程能连续理解；自动检查只证明已声明关系，不证明截图语义、清单穷尽或真实设备行为。
