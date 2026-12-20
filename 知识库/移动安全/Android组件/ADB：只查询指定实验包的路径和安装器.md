# ADB：只查询指定实验包的路径和安装器

这是 Bash 配方，面向 Android 12–15 自有实验模拟器和 SDK Platform Tools 35.x，尚未在本机核验。需要 adb 和预先获授权、已连接的实验模拟器；序列号、用户 ID 和自有包名须事先确定。

```bash
# -s 明确选择既定模拟器，防止命令落到同时连接的其他设备。
# --user 0 只查询模拟器主用户；实际实验若用其他用户，应替换为已确认的用户 ID。
# -f 显示安装路径，-i 显示安装器包名；末尾参数是子串过滤，不保证精确匹配。
adb -s emulator-5554 shell pm list packages --user 0 -f -i com.example.toy
# path 后是精确包名；只打印 base/split APK 路径，不复制这些文件。
adb -s emulator-5554 shell pm path com.example.toy
```

逐行核对返回的实际包名，排除子串命中的其他实验包。path 可能给出多个 split APK 路径；空输出或错误只说明此次查询未找到可见结果，须另查用户范围和可见性。这些 pm 子命令只读取包元数据，不安装、卸载、pull 或修改权限；adb 客户端仍可能在宿主机启动 ADB server 并与设备通信。

出处：[ADB / Send commands to a specific device](https://developer.android.com/tools/adb#directingcommands)；[Call package manager (pm)](https://developer.android.com/tools/adb#pm)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

预期结果：输出过滤后的包名、安装路径、安装器，以及指定包的 base/split 路径；具体格式取决于设备版本。本次未运行 adb，未查看或枚举设备，未实测。

## 本地参考原文

- [AndroidADB工具：全文](../../参考资料/引用原文/AndroidADB工具/原文.html)
