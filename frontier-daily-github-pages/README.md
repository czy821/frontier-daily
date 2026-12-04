# 夜航灯 · Frontier Daily（通义千问 API Key + GitHub Pages 每晚 22:45 自动更新）

本仓库为**纯静态独立网页 + 通义千问（阿里云百炼 DashScope）API 驱动**的每日 36 分钟反焦虑深读网站，支持 40 天完整滚动存档、整期与单条内容永久收藏、按日期查找及多源情报（前沿产品、商业落地、岗位薪资、高校项目与论文）。

## 方式一：GitHub Actions 每晚 22:45 自动调用千问 API（推荐，Key 零泄露）
1. 将本压缩包全部文件（含 `.github/workflows/daily-update.yml`）推送到你的 GitHub 公开仓库。
2. 进入仓库 **Settings → Secrets and variables → Actions → New repository secret**：
   - 必填：`DASHSCOPE_API_KEY` = 你的阿里云百炼千问 API Key（以 `sk-` 开头）
   - 可选：`LLM_MODEL` = `qwen-plus`（默认，也可填 `qwen-max` / `qwen-flash`）
   - 可选：`DASHSCOPE_BASE_URL` = 北京站默认 `https://dashscope.aliyuncs.com/compatible-mode/v1`；新加坡国际站填 `https://dashscope-intl.aliyuncs.com/compatible-mode/v1`（或填你的业务空间专属域名）
3. 进入 **Settings → Pages**，Source 选择 **GitHub Actions**。
4. 进入 **Actions → Daily Frontier Brief Update (22:45 BJT) → Run workflow** 手动测试一次；之后每天 **UTC 14:45（北京时间 22:45）** 自动拉取多源情报并调用千问生成全新 36 分钟深读刊，同时自动维护 40 天滚动存档。

## 方式二：静态网页浏览器端直连千问 API Key（BYOK）
直接打开网页点击右上角 **「接入 API Key」**，已默认选中 **「通义千问 · 阿里云百炼（北京/中国站）」** 和 `qwen-plus`，粘贴 `sk-...` Key（仅存本机浏览器 `localStorage`）即可随时一键生成全新今日刊。
