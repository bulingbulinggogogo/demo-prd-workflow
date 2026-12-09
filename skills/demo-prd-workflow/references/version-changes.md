# v0.3.34 截图通道诊断与自动恢复

基线：v0.3.33。新增通用恢复流程、可执行正常UI采集辅助工具和正反例，不改变产品事实、37条稳定要求原文、可见范围、源码呈现合同或正式PRD唯一发布入口。

- 将工具连接/能力错误、本地入口问题、依赖缺失、401/403、画面错误与原生弹窗分别处置；相同通道重试一次，允许的已有替代通道尝试一次；访问拒绝与指定浏览器不被绕过。
- 通过现有本地HTTP和隔离Playwright/Chrome采图；没有可用本地通道时保留待验，不将GitHub部署或自动下载软件设为前提。
- 新增逐张即时manifest、独立会话、入口指纹、显式状态/入画检查、外层滚动记录、失败图保留和重跑唯一文件名。只支持正常UI，拒绝force/任意脚本和源码呈现误标。
- 新增35项策略/配置及PNG解码回归，并要求真实浏览器对照测试；通过数量、DOM存在和PNG文件均不替代像素目视、Word实物、真实后台或用户接受。
- 无删除、替代或弱化R01—R37。受影响条目在requirements-implementation中追加本参考及测试入口；原要求文本与指纹保持各发行基线原值。
- 本地项目适配资料与公开通用包分别保留既有边界；不把本地路径、真实样本、截图或项目专用配置上传公开仓库。

# Release notes

## 0.3.33

- A page can hold its own grouped rules as well as child modules and shared references. The generated Word document preserves the hierarchy of rules within each table cell.
- Page breaks belong before the page heading. Layout checks examine the heading and its table together.
- Figure checks read the actual figure IDs and verify that each image, caption, and locator appear together on the rendered page.
- The public distribution uses synthetic catalogue, booking, and service-request examples. Project profiles and deployment links are excluded.

## 0.3.32

Image review records which illustrations survive revisions, which are replaced, and whether each replacement serves the same purpose.

## 0.3.31

The workflow binds each run to the requirements document and checks all 37 requirements at intake and at final review. The formal release command verifies the candidate Word file and its supporting evidence.
