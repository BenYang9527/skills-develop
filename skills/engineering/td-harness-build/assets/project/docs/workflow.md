# 协作流程

## 流程图

```mermaid
flowchart TB
    START["想法或已有需求"] -->|选入本轮| P1

    subgraph PRODUCT[本次产品任务]
        P1["① Clarify<br/>澄清目标与范围<br/>建档前确认处理方式"]
        P2["② Design<br/>比较方案，提出交付建议"]
        P3["③ Confirm<br/>用户确认需求与 AC"]
        P1 --> P2 --> P3
    end

    P3 -.->|本轮暂缓的讨论| POOL["Discussion Pool<br/>Backlog 登记并链接"]
    POOL -.->|后续选中| NEXT["后续轮次 Discussion"]

    P3 -->|仅做产品| PRODUCT_DONE["产品要求已确认"]
    P3 -->|继续开发| READY["确认整体方案<br/>授权启动指定 Task"]
    READY -->|已授权且依赖就绪| D1

    subgraph DEVELOPMENT[开发阶段 · 每个 Task]
        D1["① Clarify<br/>核验需求、拆分与 AC"]
        D2["② Plan<br/>细化当前任务方案与检查"]
        D3["③ Implement<br/>实现与自测，按授权在本地提交"]
        D4["④ Docs<br/>同步受影响的长期文档"]
        D5["⑤ Review<br/>独立验收，核对授权"]
        D6["⑥ Submit<br/>提交准备，核对范围与授权"]
        D1 -->|核验通过| D2
        D2 -->|范围内且计划就绪| D3
        D3 --> D4 --> D5
        D5 -->|条件满足| D6
    end

    D1 -->|有硬阻塞| FIX["受影响的 Task 等待<br/>需用户决定时由主 Agent 汇总提问"]
    FIX -->|条件恢复或决定已确认| D1
    D6 -->|按授权交付| DONE["核实并报告交付结果"]

    classDef confirm fill:#fff4df,stroke:#b7791f,color:#332400;
    classDef stop fill:#fff0f0,stroke:#c05656,color:#512020;
    classDef result fill:#edf8f1,stroke:#42845a,color:#183f25;
    class P3,READY confirm;
    class FIX stop;
    class PRODUCT_DONE,DONE result;
```

圈号表示阶段顺序。快速处理与完整流程共用上述阶段，任务记录按 AGENTS.md §2.1 执行。完整流程的开发 Clarify 和 Plan 共用 `01-plan.md`，分别从 §1 和 §2 开始。实线表示阶段推进，虚线表示暂缓内容的去向。资料存放见 AGENTS.md §2.2.2，失败处理见 §2.3.4。
