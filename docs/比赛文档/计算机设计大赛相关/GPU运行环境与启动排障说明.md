# GPU 运行环境与启动排障说明

## 适用范围

本说明用于 `central-edge-model-service` 的部署与排障。

当前项目中的共享分类模型服务基于 `vLLM + HuggingFace 权重` 运行，默认需要使用 NVIDIA GPU。宿主机即使已经安装了显卡驱动，如果 Docker 没有正确接入 NVIDIA Container Toolkit，容器仍然无法使用 GPU。

## 典型现象

如果宿主机 GPU runtime 没有配置好，构建镜像通常可以成功，但启动 `central-edge-model-service` 时会失败，常见现象包括：

- `docker compose up -d` 时提示 `dependency failed to start`
- `docker logs tanwei-central-edge-model-service` 中出现：
  - `Failed to infer device type`
  - `libcuda.so.1: cannot open shared object file`
- 或者在显式为服务声明 GPU 后出现：
  - `could not select device driver "nvidia" with capabilities: [[gpu]]`

这些现象都说明问题不在业务代码，而在宿主机 Docker 的 GPU 运行时配置。

## 根因说明

`central-edge-model-service` 通过 `docker-compose.yml` 为 `vLLM` 申请 1 块 NVIDIA GPU。

这要求宿主机同时满足以下条件：

1. NVIDIA 显卡驱动可用
2. `nvidia-smi` 可在宿主机正常运行
3. Docker 已安装并启用 NVIDIA Container Toolkit
4. Docker 能把 GPU 设备暴露给容器

如果只满足前两项，而 Docker 没有配置 GPU runtime，`vLLM` 在容器内仍然看不到 `libcuda.so.1`，因此无法推断设备类型并直接退出。

## 前置检查

先在宿主机执行：

```bash
nvidia-smi
docker info | grep -A5 Runtimes
docker run --rm --gpus all nvidia/cuda:13.0.1-base-ubuntu24.04 nvidia-smi
```

预期结果：

- `nvidia-smi` 能看到本机 GPU
- `docker info` 的 `Runtimes` 中包含 `nvidia`，或 Docker 已能正常处理 `--gpus all`
- CUDA 基础镜像容器内也能运行 `nvidia-smi`

如果最后一条失败，说明 Docker 侧 GPU runtime 还没有配置完成。

## Ubuntu 24.04 安装步骤

适用于本项目当前使用的 Ubuntu 24.04 环境。

```bash
curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey \
  | sudo gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg

curl -fsSL https://nvidia.github.io/libnvidia-container/stable/deb/nvidia-container-toolkit.list \
  | sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' \
  | sudo tee /etc/apt/sources.list.d/nvidia-container-toolkit.list > /dev/null

sudo apt-get update
sudo apt-get install -y nvidia-container-toolkit

sudo nvidia-ctk runtime configure --runtime=docker
sudo systemctl restart docker
```

如果当前环境是 WSL2 且 `systemctl` 不可用，需要改用对应的 Docker Desktop / WSL 服务重启方式。

## 安装后验证

安装完成后再次执行：

```bash
docker info | grep -A5 Runtimes
docker run --rm --gpus all nvidia/cuda:13.0.1-base-ubuntu24.04 nvidia-smi
```

确认 GPU 已能进入容器后，再启动项目服务：

```bash
docker compose up -d --force-recreate central-edge-model-service
docker compose up -d
docker compose ps
docker logs tanwei-central-edge-model-service
```

## 项目侧当前约束

当前仓库已做如下约束，避免 GPU 配置遗漏：

- `central-edge-model-service` 在 `docker-compose.yml` 中显式申请 NVIDIA GPU
- 健康检查不再只看 HTTP 存活，而是检查 `upstream_ready`
- `central-edge-model-service` 只有在本地 vLLM 真正 ready 后才会被 edge-agent 依赖启动

因此，如果容器仍然无法启动，应优先检查宿主机 Docker GPU runtime，而不是业务代码。

## 常见问题

### 1. 镜像已经构建成功，为什么启动还会失败？

镜像构建只需要下载依赖和复制文件，不要求 GPU 可用。真正启动到 `vLLM` 时才需要访问 CUDA 和 GPU 设备。

### 2. 宿主机 `nvidia-smi` 正常，为什么容器里不行？

因为显卡驱动正常不代表 Docker 已经接入 NVIDIA Container Toolkit。容器拿不到 GPU 时，仍然会报 `libcuda.so.1` 或 `Failed to infer device type`。

### 3. 修复 GPU runtime 后需要重新 build 镜像吗？

通常不需要。GPU runtime 是宿主机 Docker 配置问题，修复后重新 `docker compose up -d --force-recreate central-edge-model-service` 即可。
