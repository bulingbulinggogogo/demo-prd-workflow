# 独立清单到正文 总览及状态图的门槛

本参考涵盖交付范围、导航总览、独立归属、同格文字层级、呈现边界、正文角色与实际覆盖合同，保留 0.2.9 的容器、状态和后果门槛及 0.3.1 的归属门槛。先从本轮正常入口的实际界面、控件条件、动作后结果及可用源码独立列清单，再组织正文；不能由已有模块或图片反推清单。旧稿与前轮库存只作差异候选，每项回源核实。源清单与作者模型分别保存并绑定指纹；复核者检查是否存在未登记容器、分支或错误归属。代码定位留内部证据。

## 交付范围与总览门槛

0.3.4 在独立清单声明 `deliveryScope`，作者模型另声明对应 `deliveryScope`，先核授权范围再审模型自洽。当前受支持类型为 `full_prd` 和 `verification_excerpt`：前者表示约定产品范围的完整稿；后者只用于验证片段。用户限定某个子产品或独立范围时，先明确该稿的产品边界与归属根，不能把未完成的全产品稿改成片段后当完整交付。

独立清单的字段为：

```json
{
  "deliveryScope": {
    "artifactType": "full_prd",
    "sourceIds": ["本轮交付范围依据ID"],
    "reason": "本轮用户授权的范围及沿用决定",
    "baselineModel": {
      "path": "本次实际上一版模型路径",
      "sha256": "该文件的真实SHA256"
    }
  }
}
```

作者模型声明 `deliveryScope: {artifactType: "full_prd"}`，类型必须与独立清单一致。完整稿必须有真实 `productOverview`，导航图与入口组成覆盖所有且仅 product 主章；有共同工作区时还须先生成 `interfaceOverview`，并按[界面组成合同](interface-structure.md)审核真实区域及页面模块。独立归属根、产品章顺序及实际 Word 中的对应表内图文一起核对。共用篇或待确认问题附录不进入产品根。

现有全稿修订且真实旧模型可用时提供 `baselineModel`；相对 path 以独立清单所在目录解析，读取真实文件并核指纹，再比较上一版 product 章与本版独立根的有序 `{id, title}`，同时保护 root ID、标题及顺序；只保留 ID 却改成验证专题标题也必须有已确认结构变更依据。只有旧 Word 而没有旧模型时，读取其目录、产品总览和已确认结构，记录旧文件指纹，并独立冻结根顺序及旧图处置映射，再人工核对本版继承；不得伪造旧模型或声称已通过 baselineModel 自动比对。首次成稿同样不伪造基线。两种情况仍必须通过完整稿总览和独立根门槛。只有用户明确确认了结构变化，才在 `inventory.deliveryScope.structureChange: {reason, sourceIds}` 登记具体依据；它不是让作者任意重组目录的豁免。范围、产品根和完整性不能靠同步修改模型与清单来互相证明。

验证片段的作者模型使用 `artifactType: "verification_excerpt"`；标题明确“验证／片段／样稿”等性质，并提供 `model.deliveryScope.notice` 明确“非完整／不是完整／不替代完整”等限制。notice 必须逐字出现在实际标题中，不能只存在于不会打印的 subject 元数据。片段不作为完整稿产品总览、全部模块和分页验收的替代；完整交付仍按真实产品基线完成。

全稿修订还要反查旧规则、状态、截图、公共引用和待确认问题的处置映射，防止只补产品总览却漏掉其他正文。工具检查声明及实物，无法自动证明用户授权、结构变更理由或全部来源已经被穷尽；这些仍由独立复核确认。

运行 `python scripts/delivery_scope_audit.py 独立清单.json --model 当前模型.json --docx 当前Word.docx --out 交付范围核验.json`。只做生成前模型检查时省略 `--docx`；实际交付必须核真实 Word。构建器与其他门槛共同调用，不把该报告单独当全部验收。

## 三个判断分开

1. 模块按业务关系拆并。有独立内容、操作或数据后果的页面、弹窗、抽屉保留具名模块或编号子模块身份。相同弹窗载体的不同内容可以同一容器分状态，不强制每个按钮或状态新开章节。
2. 正文按含义合并。共同定义一次；使用处保留入口、模式、数据保留/清空、并行处理和返回差异的短句或明确引用，不能靠研发跨处推导。规则清单反查正文后，仍核条件、对象、结果及例外。
3. 图片按阅读用途保留。总览行同列主界面及本层直接组成中需独立理解的主要弹窗、抽屉或展开内容，分别有完整图和名称。入口图不代替展开画面，详情有图不代替总览充分。同源图可在总览、详情各出现；这不等于重复正文。细微状态图放所属模块，不在每级总览重复堆入。

保留自然比例、可读尺寸、普通段落行内图片及图注、单层外表。总览组成、全篇状态覆盖分别给结论，不以图数/页数/模块数当完成证据。正常可见范围及已确认截图标准不因精简放宽。

## 独立文件与模型绑定

完整最小例见 `templates/independent-coverage.example.json` 与 `templates/prd-model.example.json`。两份模板绑定 `templates/example-source.md` 的真实文件指纹；该文件明确是虚构结构测试夹具，不是实际产品取证。模板图像不存在，结构及写作复核均 pending；仅用来演示关联格式，实际使用必须替换来源、图片及复核记录。独立文件：

- `schemaVersion: independent-coverage-v1`、`scope`、`sourceFiles`（实际path/sha256）。
- `inventoryReview`：实际reviewer、method及status verified或pending。只在真实独立回源复核后填verified。
- `structureBasis`：`mode` 为 navigation／linear／user_defined，另有 `description` 和 `sourceIds`。取值及归属判断唯一说明见[结构依据](semantic-hierarchy-and-overviews.md#先冻结结构依据与入口归属)。
- `navigationRoots`：有序的 `{id, title, entrySurfaceId, sourceIds}`，每个入口容器均为 included。`structureReview` 记录实际 `status`（verified／pending）、`reviewer` 和 `method`，说明独立根、并列入口及容器归属如何回源核实。
- `surfaces`：id/title/kind/disposition/sourceIds；kind为page/dialog/drawer/region。disposition为included/excluded/unverified，后两者给reason。`requiresOwnIdentity`为true时须独占一个具名身份，根入口对应product章，其余对应page/module；`overviewParentId`为应展示其主要界面的父容器ID，主界面可填自身。这里是业务成文的直接组成归属，不把每个链接去向机械降成当前页的子模块；流程中的独立页面可归自身总览，再由章节总览衔接。
- 0.3.1 及以后的每个 included surface 增加 `navigationOwnerIds`（非空，引用已登记根）和显式的 `parentSurfaceIds` 数组（无真实父容器时为空）。根入口只归本根，其 `entityId` 绑定对应产品章。其他产品章中的容器只能归该章的根；多根使用的容器绑定共用定义，并在每个使用根留有效引用。直接父容器关系须真实、无环且在模型归属中可追溯，不能通过修改总览放置来遮蔽归属冲突。
- `states`：id/surfaceId/disposition/sourceIds/trigger/expectedVisible/visibleChange。`overviewRequired`表示本层总览应完整展示该主要界面；默认主界面、内容不同的主要弹窗分别列，焦点等细微状态为false。`distinctFrom`列有不同可见结果、不得用同一静态图证明的状态。返回后数据变化需要明确证明时可设`requiresChangedValue: true`；不穷举普通样本值。
- `consequences`：id/surfaceId/disposition/sourceIds/trigger/description，登记影响实现的重要保留、清空、恢复、统计与并行结果。
- `referenceFigureIds`：本轮决定比较的旧图身份，不规定必须恢复旧图；无参考稿时可为空。

模型顶层加`coverageInventory`（独立文件路径）及`coverageBindings`：

- `inventorySha256`；独立文件变化后重新复核并更新，不静默降低原分母。
- `surfaces: [{surfaceId, entityId}]`，根入口指向对应 product 章，其余指向具名 page/module；共用容器指向完整共用定义或其内部的明确模块。
- `states: [{stateId, itemIds, figureIds, overviewFigureIds, summaryOwnerIds?}]`。每个需图状态至少有一张在其所属容器／下属模块或绑定正文动作的实际位置；跨页返回结果可放发起动作模块。总览完整图与详情特写可以同时列入图证据，不要求每张图重复放在所有位置。正文item的sourceIds与源项至少有一项交集。普通视觉状态可引用已有规则；无新的独立规则时写reason，不能编造正文。无视觉变化另填reason/sharesVisualWith；正常可见有差异仍必须给真实图。未取证填status pending和具体reason，不假填verified。
- `consequences: [{consequenceId, ownerId, itemIds, sharedRefIds, context}]`。item必须在当前动作owner内，或给当前处真实sharedRef及明确context；检查当前读者能否理解，不重复公共全文。
- `oldFigureDispositions: [{oldId, disposition, figureIds, reason}]`。disposition为retained/moved/equivalent/out_of_scope/invalid_evidence/pending，保留/移动/等价给目标图；排除和旧证据无效给依据。不同裁图须核差异未裁掉；相似指纹只作候选。

0.3.2 及以后的状态绑定可选填 `summaryOwnerIds`，指向实际打印非空总述的 owner，且该 owner 的 `sourceIds` 与本状态至少有一项交集；`bodyMode: rules_only` 的叶子不打印总述，不能登记。它允许完整状态图保留在触发动作所属的父级总述，具体规则保留在所属同格条目或真实独立子模块。交付时核对实际 Word 中对应 summary 锚点及非空文字，不能只凭模型中的 summary 属性通过。该字段只补充状态说明与图的归属，不放宽 `consequences` 对具体动作结果、owner、item 或有效共用引用的要求。

`requiresChangedValue`状态的binding另给`valueChangeProof: {beforeStateId, field, before, after}`，前后值必须不同，配不同原图及真实目视。它核验记录是否有区分度，不自动识别图中文字。

每个figure加`evidenceReview`：status、reviewer、method、rawSha256、imageSha256、verifiedStateIds和fullFrameStateIds，推荐reviewedAt。仅按[采集稳定画面及入画检查](evidence-and-capture.md#滚动位置与截图坐标)实际查看原图和使用图后登记verified；method说明容器边界、关键控件及结果的真实可见位置，fullFrameStateIds说明已经完整展示哪些主要界面。DOM存在、固定延迟或fullPage选项不独立证明完整。旧scopeReview可继续证明范围，不能代替本轮状态内容复核。未改变的真实旧图可基于当前来源及范围复核后复用，说明未重新运行。

## 同格文字层级与呈现绑定

独立清单的 `presentationUnits` 每项含 `id`、`title`、`surfaceId`、非空 `sourceIds`、`kind`（page／region／component／field／action／navigation）、`presentation`（row／inline）及可选 `parentUnitId`。先依据真实语义父子及本轮已确认的阅读形式冻结；不能由已有 Word 的行数或模块数倒推。0.3.3 及以后的每个实际 module 都须有 row 呈现声明，避免用未登记子模块绕开行边界核查。页面内部区域、卡片、字段和动作通常为 inline；文字有下级不意味着增加表格行。

0.3.3 及以后的 row 项须给 `rowBoundary: {kind, reason, sourceIds}`。kind 为 independent_page／independent_dialog／independent_workflow／user_layout；reason 解释独立职责或已确认阅读分段，sourceIds 与本项来源相交。字段有来源、ID、截图或很长，均不自动证明独立功能；用户要求同格时必须按同格组织，不能用虚构的 rowBoundary 绕开。

`presentationReview` 含 `status`（verified／pending）、`reviewer` 和 `method`，记录语义父子、同格展开和拆行依据如何复核。成稿模型的 `presentationBindings: [{unitId, entityId}]` 与清单逐项对应。row 绑定实际 page/module 等行实体，不同 row 对应不同实体和实际 Word 行；inline 绑定所在行的 `group.id` 或 `item.itemId`，不用递归 module 代替同格子项。

组标题使用原生列表第0级；items 使用第1–8级。顶层 item 的 parentId 指向所在 group.id，子项指向最近上一级 itemId；父项在前、分支连续。核绑定实体最近的已登记语义父项与 parentUnitId 一致，同时核最近 row 归属；每个 inline 条目实际位于该 row 的同一需求详情格。实际 Word 再核规则书签、完整正文、原生级别、父子顺序与同格关系。不能把全篇曾出现某一级列表当作层级通过。

有直接子 row 单位的父 owner 须实际打印非空 summary，不能使用 bodyMode: rules_only，且总述去除空白及 Unicode 标点后不能与标题同文；机检为 row_parent_printed_summary 和 row_parent_summary_not_title。模块内部同样先总述，再在同格用“内部组成→区域→卡片／字段→条件／结果”表达实际关系。实物复核应能顺着文字看懂完整模块，不用行数、条数或图数代替可读性。完整合同见[语义层级](semantic-hierarchy-and-overviews.md)及[成稿合同](writing-and-docx-contract.md)。

## 正文角色与仅证据保留

独立清单增加 `editorialFacts: [{id, factRole, sourceIds, evidence, originalText?, sampleLiterals?}]`。`factRole` 为 product_rule／sample_observation／ui_configuration／ui_copy／unresolved；`evidence` 必须含真实文件的 `path` 和 `sha256`。混合来源先拆事实，`originalText` 保存需要防止回流的原始样本或未决观察。不能把来源文件存在当作已判断来源支持该规则；角色与支持范围仍需实际复核。

`sampleLiterals` 是需要拦截回流的明确样本字符串数组，仅 sample_observation／unresolved 可登记。每个已登记字符串均不设长度阈值，按去除空白后的内容检查所有公开文字。sample_observation 的 `originalText` 去除空白后长度为 2–7 个字符，且含字母、汉字等 Unicode 字母字符时，必须显式登记；用于防止短项目名、代号等漏审。其他明确样本标识也建议登记。纯数值或比例（如 `1`、`1/2`）不强制登记，由 `editorialReview` 按角色复核；不能把单个数字不加区分地设为禁用字符串。真实选项和固定配置另列 ui_configuration，不能因数值相同被当作样本删除。

模型增加 `editorialDispositions: [{factId, treatment, itemIds, questionId?, reason}]`，与事实清单一一对应：

- `treatment` 为 rule／field／ui_copy 时，非空 `itemIds` 指向对应正文条目，每个条目与该事实的 `sourceIds` 至少有一项交集。全部正文条目都须被有效处置记录覆盖。
- `treatment` 为 evidence_only 时，`itemIds` 为空，事实角色须为 sample_observation 或 unresolved。原值和观察结果留证据，不为凑覆盖率生成正文句子。
- `treatment` 为 pending_question 时，同样不绑定正文条目，并以 `questionId` 指向已有真实业务问题。正文可以短引编号，但不能把待决观察或推荐变为规则。没有答案的原问题继续未决。
- 各项 `reason` 说明为何这样处理；必要的字段、配置和规则必须拆成独立事实后分别绑定，不将整条混合观察伪装为纯规则。

`editorialReview` 含 status（verified／pending）、reviewer 和 method。复核范围包括模块身份及标题、总述、具体规则、引用、图注及定位文字。样本或未决事实的完整 `originalText` 不得回流任何公开文字；脚本对去除空白后至少 8 字的原文直接核验，短标识通过上述 `sampleLiterals` 核验，未命中的语义性改写仍需人工复核。脚本另将“示例／样例／当前演示／本次打开时／图中第”等作为候选提示。确属固定产品文案而需保留的候选，在 `editorialReview.candidateDecisions` 逐项登记 `{path, decision: retain_product_text, reason, textSha256}`；不能批量豁免样本叙述，数字本身不构成删除理由。字段和位置由脚本输出提供，不猜路径。机器检查不是语义判断，只有实际逐项复核后才能填 verified。

重要后果若只是单次样本或未决观察，独立 `consequences` 条目增加 `factRole: sample_observation|unresolved` 和 `editorialFactId`。对应 `coverageBindings.consequences` 用 `status: evidence_only` 与相同 `editorialFactId`，保留原因；该事实的 editorial disposition 必须为 evidence_only 或 pending_question，且真实证据文件与指纹通过。它代表事实仍被追踪，不代表业务规则已确定。产品规则后果仍按原 owner／item／sharedRef 合同验证，不能用仅证据处置隐藏已定义规则的遗漏。

## 执行与完成状态

```text
python scripts/navigation_structure_audit.py 独立清单.json --model 当前模型.json --docx 当前Word.docx --out 本轮核验目录/导航归属核验_YYMMDD_HHmm.json
python scripts/presentation_editorial_audit.py 独立清单.json --model 当前模型.json --docx 当前Word.docx --out 本轮核验目录/同格层级与正文角色核验_YYMMDD_HHmm.json
python scripts/interaction_coverage_audit.py 独立清单.json --model 当前模型.json --docx 当前Word.docx --out 本轮核验目录/交互归组与阶段覆盖核验_YYMMDD_HHmm.json
python scripts/independent_coverage_audit.py 独立清单.json --model 当前模型.json --docx 当前Word.docx --image-ledger 图文实际索引.json --out-dir 本轮核验目录
```

归属审核的 `--docx` 在建模阶段可省略，该结果只用于继续构建；交付时必须传实际 Word。归属报告按实际上海时间追加文件名后缀。

模型 `schemaVersion: 0.3.4` 必须先核交付范围与完整稿产品总览，再执行根归属、同格层级与正文角色、[交互归组及条件阶段覆盖](interaction-and-state-coverage.md)、原有覆盖核验。独立清单仍使用 `independent-coverage-v1`，新增字段由模型版本启用；旧 schema 的兼容读取只保留其原合同，不能据此宣称通过 0.3.4。可在图或目视未齐时生成工作稿，但输出 needs_verification/failed 并保留缺口；结构通过不升级为完整。纯计划无 Word 时也不报告覆盖完成。

脚本先核冻结根到产品章的完整性、顺序、入口绑定和容器归属，以及跨根共用的定义和每处引用，再核冻结身份不丢、来源指纹、具名容器、正文/图绑定、父总览完整图声明、真实图文件与当前review指纹、互斥图冲突、共享结果上下文、旧图去向，以及实际Word结构与图像放置。它不自动发现源文件遗漏分支，也不能代替结构来源、图像语义、可读性和条件/例外的实际复核。

`validationPassed`表示记录与实物检查没有发现错误；`coverageComplete/overallComplete`仅在本次已独立复核清单全部闭环且实际Word吻合时成立。另报本轮可用来源的人工复核范围、实际运行、设备/业务实测、钉钉导入及用户接受，不能扩大为所有产品已验证。范围excluded不回流正文、图片或人工问题；unverified范围只留内部核验记录。

## 针对性回归

0.3.4 另运行 `python scripts/delivery_scope_regression.py --out-dir 本轮核验目录`：完整稿缺产品总览、产品根变成验证专题、总览漏产品章或混入共用篇、基线指纹不符、片段冒充完整稿，以及模型有总览而实际 Word 丢图文等情况应失败。合法完整稿和明确标识的验证片段分别保留正例；后者通过不表示完整稿完成。

继续运行 `python scripts/navigation_structure_regression.py --out-dir 本轮核验目录`。反例保留原状态与图片，仅把并列根降入另一产品章、把共用页升为产品根、调换根顺序，或同步篡改模型及总览使其自洽，均须失败。再核多根共用缺一个入口引用、错误父容器和未登记根。正例覆盖不同数量的并列入口，以及有依据的 linear、user_defined 结构；共用定义只写一次，各使用处保留自身入口和返回。回归验证声明与绑定，真实入口是否确为该关系仍需独立观察。

0.3.3 及以后继续运行 `python scripts/inline_presentation_regression.py --out-dir 本轮核验目录`，核同格模型及实际 Word 原生列表合同。正例须包含同一模块格内的区域、卡片与字段多级文字；真实独立页面／弹窗仍保留独立行。反例须覆盖字段无依据拆行、用户已确认同格内容被拆格、行内子项错父级／错层级／错位置、遗漏展示单位，以及真实独立行被错误合并。样本原文或已登记的短样本字符串回流、短标识缺少声明、正文条目缺角色处置、证据指纹变化或把已定义规则冒充仅证据均应失败。保留固定数字配置、合法固定文案及真实的样本仅证据处置作为正例；纯数值观察不强制登记 literal，显式登记的任意长度 literal 仍严格拦截。另核有效的父级总述绑定，以及错误来源、rules_only 叶子或实际 Word 缺总述锚点的失败情况。声明、实际 Word 的同格层级及行边界、语义复核、渲染分页分别报告。交互归组及条件阶段的针对性回归见[交互覆盖合同](interaction-and-state-coverage.md)。

`python scripts/independent_coverage_regression.py --reference-docx 认可样式.docx --out-dir 本轮核验目录`验证删已冻结状态、吞独立弹窗、父总览漏弹窗、默认图冒充结果、共享引用丢失/无上下文、删除数据后果等可机检失败；另用真实Builder在内存构建混合功能组/子模块合同，核组成与实际展开同序，并故意重排子模块行确认不变量失败。同一内存回归另核breakBefore仅在已选择模块新表前生成换页段落、未选模块不新增换页，以及实际内容/书签保留；列表扫描回归核已绑定组成引用的准确分类与未绑定、文本或层级错误、真实手工符号仍被拒绝，详见[原生列表审核](native-lists-and-closeups.md)。该测试不保存或交付Word，不替代页面渲染。真实回归另核“容器已出现但仍在上滑、关键结果在画外”的失败原图须被排除，正常重拍的稳定完整图再依据其当前SHA登记；脚本不假识别动画或像素。真实图像内容及整体阅读效果另用本轮真实模块验证，不能只跑合成样例便宣称Skill全场景通过。

0.3.7 的页面、表格与下钻独立清单入口见[界面细节取证合同](interface-details.md)。正文及图均需保留能定位该页面或状态的依据。
