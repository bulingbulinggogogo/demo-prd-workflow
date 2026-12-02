# 仅纳入正常界面展示的 Demo 范围

本合同先于完整性清单、正文、截图与人工问题。源码发现的全部页面不等于本轮PRD范围；只纳入用户给定正常入口、角色、配置与数据下，经正常界面操作能展示的页面、控件及状态。源文件用来解释已展示功能，不用来扩展隐藏能力。

## 判定与路径

从用户入口建立可见交互闭包，记录每一步可见触发及前置条件。登录、输入、勾选、正常菜单、点击、悬浮、滚动、等待、键盘操作和可见返回均可构成路径。用户明确提供的正式深链入口可作为起点；AI自行猜测、枚举或手输路由不能新增范围。

每个候选页面、弹层、控件和状态分别处置：
- included：有本轮正常路径和依据。初始关闭、点击后出现的弹窗／抽屉属于纳入；已纳入按钮的正常禁用、处理中、错误等状态仍纳入。
- excluded：隐藏、功能锁定、缺少正常入口、仅手输地址可达、需解除样式／改开关／强制状态或注入数据才能把原本不开放的功能变成可见，或明确范围外。私下记录来源及理由，不写入正文、目录、组成、图注、图片和人工确认页（包括只读归档）。
- unverified：正常入口或显隐证据还不清楚。保留内部待核验，先继续自主查；不直接当缺失业务规则问用户，不静默纳入或当作排除完成。

可见锁定入口若本身出现在界面，只描述实际可见的锁定呈现和已定义点击结果；锁定内部能力排除。暂时disabled是正常规则，不等于功能被锁。标签、图标及静态文案不自动具有同名页面的链接能力；同名文案不能作为排除关键词。

## 状态也必须正常可达

同一路由含多个render分支时，逐个核查最终事件与初始化。返回时立即清空的结果态、在插入前remove的按钮、条件写死不成立的旧模板，不能因函数能渲染而写入PRD。内部处理条件可用于解释可见操作，但不把只在强制状态下显示的界面或控件当作功能。

最终CSS覆盖、条件组件、事件移除与权限／配置共同决定展示；不能只读前段样式、路由注册表或旧模板。不同角色和用户已经声明纳入的模式分别正常走；不自行解锁、启用实验开关、删除 hidden 属性或扩大产品权限。对已纳入功能，按截图规则用界面建立测试数据，或在隔离副本向已在用的组件提供测试数据，不能用来开放范围外入口。

## 同一范围账本贯穿全流程

采用 `templates/visible-scope.example.json` 与 `scripts/visible_scope_audit.py`。schemaVersion为demo-prd-visible-scope/1。每项有稳定ID、kind（route／surface／control／state）、parentId、status／reasonCode、真实source（path／sha256／startLine／endLine／exactText）、normalPath及关联身份bindings。baseline为实际基线文件path与sha256；多文件来源由逐条source指纹绑定，不能把单文件SHA说成整包指纹。normalEntry记录实际起点url和description，正常路径与来源审读、真实运行分别记。

所有正文实体、图和确认条目用 `scopeIds` 引用范围ID；章／页／模块归属由结构树表达，不能借用结构ID冒充可见范围ID。图的所属行由构建器实际遍历生成ownerId。公共定义与使用实例各有scopeIds；共享引用不得把排除能力通过公共模块带入。缩范围后保留仍适用的稳定ID及历史映射，同步生成新的直接子项数量；不能为保持旧稿模块数硬留excluded项。排除项可以在内部绑定旧模块／规则／图／问题ID供查污染，但其身份不得出现在交付物。

截图逐项声明scopeIds。scopeReview含status=verified、实际reviewer、rawSha256、cropSha256、region（原图像素x／y／width／height）、visibleScopeIds及明确为空的excludedScopeIds，绑定实际raw／crop文件和未缩放裁图区域；逐张人工核对可见范围。builder图文ledger可在每个placement写scopeReview，或在顶层scopeReviews按instanceId／captureId映射。机器只查身份、路径与指纹，不能识别像素内容；不能批量伪填review。一个入口画面不能代替所有互斥状态。复用档案截图须同一完整基线、正常入口和配置，明确采集时间及复用范围；不能把旧图称为本轮运行结果。访问被拒绝时不换通道绕过；受阻部分独立报告，不凭截图目录存在声称已实测。

## 与原核查工具的关系

先审完整范围账本，保留excluded/unverified独立证据，再用本工具project对surface、joint、rules与confirmation输入生成只含included的独立投影。不得修改旧源码、旧清单或旧脚本；投影记录输入、账本、输出指纹及省略身份，引用双向一致，混合纳入和排除的事实先拆开。

```text
python scripts/visible_scope_audit.py audit 范围.json --payload 本轮模型.json --docx 实际Word.docx --figure-ledger 图文实际索引.json --confirmation 确认目录.json --out 范围实物审核_YYMMDD_HHmm.json
python scripts/visible_scope_audit.py project 范围.json --kind joint --input 完整内部清单.json --output 纳入范围清单_YYMMDD_HHmm.json --out 投影审核_YYMMDD_HHmm.json
```

本工具audit也支持 --captures 读取旧joint的captures数组；--figure-ledger读取新builder的placements及wordAnchors。两种输入都要求实际截图scopeReview；前者与后者任选真实使用的图证据，不能把矩形测试图记为业务截图验收。Word中的非内部稳定书签须登记到对应node.bindings.wordAnchors；总览可关联多个included范围，任何excluded引用均拒绝。标题等固定结构也需明确included身份，不能用结构ID冒充scopeIds。

旧surface／joint中的unreachable/excluded表示纳入范围内部的取证处置，不承担隐藏能力的范围筛选。旧工具仅在included投影运行；隐藏项不加入其正文分母，也不冒充gap、blocked_rule或用户必答问题。人工确认页先排除纯技术核查项，再只收纳入范围内真正未定义且影响产品显示、操作或业务结果的问题与独立优化；不把隐藏源码做成归档展示或问“是否开放”。用户以后主动授权扩展隐藏能力时，另建明确目标范围及新版本，不回改本次忠实稿。

## 交付审核

同时要求真实Word结构合同通过与范围实物审核通过。逐项查正文、总览组成、标题、图注、全部实际图片及确认页没有排除身份；从既有全量稿缩范围时，还要检查共用总览图和残留章节引用。真实Word/bookmark与模型逐段绑定，防止漏登记的整行绕过范围检查。

工具直接输出scopeValidationPassed、artifactScopeAuditComplete及scopeCounts（included／excluded／unverified）；未提供全部实际产物或尚有unverified时，不得声称实物范围审核完成。includedCoverageComplete须另根据旧联合工具对included投影的真实报告、清单及人工核验汇总，不是范围工具自动证明的字段。交付分别报告两者、范围排除／未知数与实际运行／截图状态。已有范围排除不使范围内必然失败；纳入范围缺规则或缺图仍保留缺口。无未知问题不凑清单；结构自查、范围审核和用户验收分开。

具体产品路由、功能名、锁定项和图例留本轮项目账本，不写成跨产品固定清单。

