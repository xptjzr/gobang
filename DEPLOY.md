# Gomoku 五子棋 - 跨局域网部署指南

## 方式一：Docker 部署到云服务器（推荐，永久有效）

### 1. 准备一台云服务器
- **阿里云** 轻量应用服务器 / ECS，最低配即可 (~50 元/月)
- **腾讯云** 轻量应用服务器 / CVM
- 或任何有公网 IP 的 Linux 服务器
- 系统选 **Ubuntu 22.04** 或 **CentOS 7+**

### 2. 安装 Docker
```bash
curl -fsSL https://get.docker.com | bash
```

### 3. 上传代码并启动
```bash
# 把整个 fiveflag 文件夹上传到服务器，然后:
cd fiveflag
docker compose up -d
```

### 4. 开放防火墙端口
云服务器需要在安全组中放行 **5000** 端口（TCP）。

### 5. 访问
浏览器打开 `http://<服务器公网IP>:5000`

---

## 方式二：内网穿透（0 成本，适合临时用）

### 使用 frp（推荐）
1. 找一个免费 frp 服务，或自建 frp 服务器
2. 在本地运行 frp 客户端，映射 5000 端口
3. 获得公网地址，分享给朋友

### 使用 ngrok
1. 注册 https://ngrok.com
2. 下载 ngrok，获取 authtoken
3. 运行: `ngrok http 5000`
4. 获得公网 URL（如 https://xxx.ngrok-free.app）

---

## 方式三：局域网（同一 WiFi）

```bash
# Windows: 双击运行
start.bat

# 或直接:
python server.py
```

浏览器打开显示的局域网地址（如 `http://192.168.1.5:5000`）。

---

## 玩法

1. 所有人打开同一个网址
2. 其中一人点击 **Create Room**，获得 4 位房间号
3. 其他人点击 **Join Room**，输入房间号
4. 或选择 **vs AI** 与电脑对弈
