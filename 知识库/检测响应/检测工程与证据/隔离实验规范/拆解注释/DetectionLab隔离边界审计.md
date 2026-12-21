# DetectionLab `Vagrantfile` 隔离边界审计拆解

对应归档原文：[`../上游原文/DetectionLab/Vagrantfile`](../上游原文/DetectionLab/Vagrantfile)（240 行，提交 `a4fd7271271e89ea597d1513f70b3611405c0135`）。

`DetectionLab` 是安全社区广泛使用的自动化检测实验靶场（包含 `logger`、`dc`、`wef`、`win10` 四台虚拟机）。从隔离工程视角审读其 `Vagrantfile`，可以直观看到“开箱即用的便捷配置”与“高危样本严格隔离要求”之间的四大冲突点：

## 1. 私有网段与公网 DNS 并存（L7、L59、L127）
- **L7（`logger`）**：`cfg.vm.network :private_network, ip: "192.168.56.105", gateway: "192.168.56.1", dns: "8.8.8.8"`
- **L59（`dc`）**：`cfg.vm.network :private_network, ip: "192.168.56.102", gateway: "192.168.56.1", dns: "8.8.8.8"`
- **L127（`wef`）**：`cfg.vm.network :private_network, ip: "192.168.56.103", gateway: "192.168.56.1", dns: "192.168.56.102"`
- **审计结论**：虽然靶场在 `192.168.56.0/24` 建立了私有网段，但同时保留了 Vagrant 默认的 NAT 网卡且 `logger`/`dc` 直接指向公网 `8.8.8.8`。若直接在此拓扑下运行真实恶意载荷，样本可通过默认 NAT 路由直连互联网或借助域控 DNS 转发外泄。进入实测前必须断开 NAT 网卡并将 `dc` 的上游转发器改指隔离网段内的 Sinkhole。

## 2. 双向剪贴板默认开启（L24、L99、L165）
- **L24 / L99 / L165**：`vb.customize ["modifyvm", :id, "--clipboard", "bidirectional"]`
- **审计结论**：多台虚拟机显式启用了宿主机与客户机之间的**双向剪贴板共享**。在恶意样本分析场景中，客户机内恶意进程可持续读取宿主机剪贴板（窃取宿主机口令/Token）或向剪贴板注入恶意文本。隔离加固时必须将其改为 `disabled`。

## 3. 宿主机 DNS 代理转发开启（L25、L100、L166）
- **L25 / L100 / L166**：`vb.customize ["modifyvm", :id, "--natdnshostresolver1", "on"]`
- **审计结论**：该参数令 VirtualBox NAT 引擎将客户机的 DNS 请求直接委托给宿主机操作系统解析，导致隔离实验中的恶意域名查询会直接进入宿主机 DNS 缓存、企业内网 DNS 服务器甚至触发企业 SOC 对宿主机的误报。高危实验必须设为 `off` 并切断 NAT 网卡。

## 4. 宿主机目录同步（L46、L115、L178）
- **L46**：`override.vm.synced_folder './', '/vagrant', type: 'rsync'`
- **L115 / L178**：`override.vm.synced_folder '.', '/', type: 'winrm'`
- **审计结论**：目录同步仅应在构建配置（Provisioning）阶段使用；在进入样本执行阶段前必须禁用所有双向共享挂载（设置 `disabled: true`），防止勒索软件或破坏性载荷反向加密宿主机项目目录。
