---
pageClass: aira-handbook
---

<script setup>
import { withBase } from "vitepress"
</script>

# 第一次用 Airalogy Platform

林同学在实验室测了一个候选化合物 C-17。加药后，细胞的 ATP 发光只有对照的七成。她把结果带到组会上，陈教授问了一句：“那细胞也少了三成吗？”

在[《和 Aira 做一次药物发现研究》](./drug-discovery)里，你可以跟着林同学查原始读数，请 Aira 帮忙整理记录，再打开成像结果，看看她最后怎样回答这个问题。练习用的是模拟数据，两份协议和三张原表都可以下载。

![C-17 科研任务草稿，上面写着陈教授和林同学想弄清的问题](/manual/drug-discovery/task.png)

## 我想先做哪件事？

想记下这次实验怎么做、看到了什么，用**文档**。想让大家按同一种方法做、填同样的几项数据，就把步骤和要填的项目写进**协议（Protocol）**。每做一次实验，在这份协议下填一条**记录（Record）**。

| 手头的事 | 从这里开始 |
| --- | --- |
| 今天想写一页实验笔记，附上原图 | [把项目当作实验记录本](./lab-notebook)，从「文档」里的实验记录模板开始。 |
| 刚加入课题组 | [找到项目，交第一条实验记录](./welcome)。如果你负责建组，可以先[邀请成员、设置权限](../lab-admin/)。 |
| 要开一个新课题 | [和导师写下研究问题](./drug-discovery#plan)。有成熟的记录表就[从模板建协议](./first-protocol)，也可以[请 Aira 起草](./aira-protocol)。 |
| 要按课题组已有的协议填数据 | [填一条 Record](./first-record)或[把读数告诉 Aira](./aira-record)。手里已经有 Excel 或 CSV，可以[整张表导入](./first-import)。 |
| 要比较两份实验结果 | [看看林同学怎么算读板和成像的结果](./drug-discovery#analysis)，或[向 Aira 提问并保存分析方法](./aira-analysis)。 |
| 明天要开组会 | [用 Aira 回顾我的一周](./weekly-review)，从周报点回当天的记录和上次组会的决定。 |
| 要把课题交给另一位同学 | [看看陈教授留下了哪些数据，为什么还要再做一次成像](./drug-discovery#handoff)。 |

如果只是想随手记一个想法或一篇论文的读书笔记，可以直接[写第一份研究文档](./first-document)。

## 下载案例

<a :href="withBase('/manual/cell-viability/c17-discovery.zip')" download>下载 C-17 练习包</a>，解压后就能看到协议、原表、导入表和林同学的交接说明。建议在自己的练习项目里试一遍。

[完整使用手册](../user-guide/)

<style src="./handbook.css"></style>
