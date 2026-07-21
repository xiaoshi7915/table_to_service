# SQL安全验证与CTE语法支持方法及系统 - Mermaid流程图

## 图1：SQL安全验证与CTE语法支持方法的整体流程图

```mermaid
flowchart TD
    Start([开始]) --> S1[SQL语句接收步骤<br/>接收待验证的SQL查询语句]
    S1 --> S2{查询类型验证<br/>是否为SELECT或WITH开头?}
    S2 -->|否| Error1[抛出异常:<br/>只允许执行SELECT查询语句]
    S2 -->|是| S3[危险关键字检测步骤<br/>使用正则表达式匹配单词边界<br/>检测DROP、DELETE、CREATE等危险关键字]
    S3 --> S3Check{检测到危险关键字?}
    S3Check -->|是| Error2[抛出异常:<br/>检测到危险关键字]
    S3Check -->|否| S4[SQL注入模式检测步骤]
    S4 --> S4_1[SQL注释注入检测<br/>检测--和/* */]
    S4_1 --> S4_2[UNION注入检测<br/>检测UNION SELECT]
    S4_2 --> S4_3[危险函数调用检测<br/>检测xp_*函数]
    S4_3 --> S4Check{检测到SQL注入模式?}
    S4Check -->|是| Error3[抛出异常:<br/>检测到SQL注入攻击]
    S4Check -->|否| S5[临时表检测步骤<br/>检测CREATE TEMPORARY TABLE]
    S5 --> S5Check{检测到临时表?}
    S5Check -->|是| Error4[抛出异常:<br/>禁止使用临时表，请使用子查询或CTE]
    S5Check -->|否| S6{SQL语句是否以WITH开头?}
    S6 -->|是| S6_1[CTE语法验证步骤<br/>验证WITH子句和CTE格式]
    S6_1 --> S6Check{CTE语法正确?}
    S6Check -->|否| Error5[抛出异常:<br/>CTE语法错误]
    S6Check -->|是| S8
    S6 -->|否| S7{检测到缺少WITH关键字的CTE语法?}
    S7 -->|是| S7_1[CTE语法修复步骤<br/>自动修复为正确的CTE语法格式]
    S7_1 --> S8
    S7 -->|否| S8[SQL执行步骤<br/>使用参数化查询执行SQL语句<br/>返回查询结果]
    S8 --> End([结束])
    Error1 --> End
    Error2 --> End
    Error3 --> End
    Error4 --> End
    Error5 --> End
```

## 图2：危险关键字检测流程图

```mermaid
flowchart TD
    Start([开始]) --> Input[输入SQL语句]
    Input --> Init[初始化危险关键字列表<br/>DROP、DELETE、CREATE、ALTER<br/>TRUNCATE、INSERT、UPDATE<br/>EXEC、EXECUTE等]
    Init --> Loop[遍历危险关键字列表]
    Loop --> Pattern[构建正则表达式<br/>\b关键字\b<br/>使用单词边界匹配]
    Pattern --> Match{在SQL中匹配到关键字?}
    Match -->|是| ReturnError[返回错误:<br/>检测到危险关键字]
    Match -->|否| Next{还有下一个关键字?}
    Next -->|是| Loop
    Next -->|否| ReturnSuccess[返回成功:<br/>未检测到危险关键字]
    ReturnError --> End([结束])
    ReturnSuccess --> End
    
    style ReturnError fill:#ffcccc
    style ReturnSuccess fill:#ccffcc
```

## 图3：SQL注入模式检测流程图

```mermaid
flowchart TD
    Start([开始]) --> Input[输入SQL语句]
    Input --> S4_1[SQL注释注入检测]
    S4_1 --> S4_1_1[检测单行注释注入<br/>匹配模式: --.*]
    S4_1_1 --> S4_1_2[检测多行注释注入<br/>匹配模式: /\*.*\*/]
    S4_1_2 --> Check1{检测到注释注入?}
    Check1 -->|是| Error1[返回错误:<br/>检测到SQL注释注入]
    Check1 -->|否| S4_2[UNION注入检测<br/>匹配模式: UNION.*SELECT]
    S4_2 --> Check2{检测到UNION注入?}
    Check2 -->|是| Error2[返回错误:<br/>检测到UNION注入]
    Check2 -->|否| S4_3[危险函数调用检测<br/>匹配模式: xp_\w+]
    S4_3 --> Check3{检测到危险函数调用?}
    Check3 -->|是| Error3[返回错误:<br/>检测到危险函数调用]
    Check3 -->|否| Success[返回成功:<br/>未检测到SQL注入模式]
    Error1 --> End([结束])
    Error2 --> End
    Error3 --> End
    Success --> End
    
    style Error1 fill:#ffcccc
    style Error2 fill:#ffcccc
    style Error3 fill:#ffcccc
    style Success fill:#ccffcc
```

## 图4：CTE语法验证与修复流程图

```mermaid
flowchart TD
    Start([开始]) --> Input[输入SQL语句]
    Input --> Check1{SQL语句是否以WITH开头?}
    Check1 -->|是| Validate[CTE语法验证]
    Validate --> V1[验证WITH子句是否包含SELECT语句]
    V1 --> V2[验证CTE语法格式<br/>WITH 表名 AS SELECT ... SELECT ...]
    V2 --> VCheck{CTE语法正确?}
    VCheck -->|否| Error1[抛出异常:<br/>CTE语法错误]
    VCheck -->|是| Success[验证通过]
    Check1 -->|否| Detect[检测缺少WITH关键字的CTE语法]
    Detect --> D1{检测模式1:<br/>以括号开头的SELECT语句?<br/>SELECT ... SELECT ... FROM 表名}
    D1 -->|是| Repair[CTE语法修复]
    D1 -->|否| D2{检测模式2:<br/>多个CTE但缺少WITH关键字?<br/>SELECT ... , 表名 AS SELECT ...}
    D2 -->|是| Repair
    D2 -->|否| Success
    Repair --> R1[提取CTE查询部分<br/>括号内的SELECT语句]
    R1 --> R2[从主查询的FROM子句中<br/>提取CTE名称]
    R2 --> R3[重构SQL<br/>添加WITH关键字<br/>WITH 表名 AS SELECT ... SELECT ...]
    R3 --> Success
    Error1 --> End([结束])
    Success --> End
    
    style Error1 fill:#ffcccc
    style Success fill:#ccffcc
    style Repair fill:#ffffcc
```

## 图5：系统架构图

```mermaid
graph TB
    subgraph "SQL安全验证与CTE语法支持系统"
        A[SQL接收模块<br/>接收待验证的SQL查询语句]
        B[查询类型验证模块<br/>验证是否为SELECT或CTE查询<br/>禁止修改操作]
        C[危险关键字检测模块]
        D[SQL注入模式检测模块]
        E[临时表检测模块<br/>检测CREATE TEMPORARY TABLE<br/>禁止使用临时表]
        F[CTE语法验证模块]
        G[CTE语法修复模块<br/>自动修复缺少WITH关键字的CTE语法]
        H[SQL执行模块<br/>使用参数化查询执行SQL语句]
    end
    
    subgraph "危险关键字检测模块子模块"
        C1[危险关键字列表子模块<br/>定义危险关键字列表]
        C2[单词边界匹配子模块<br/>使用正则表达式\b关键字\b进行匹配]
        C3[误判避免子模块<br/>通过单词边界匹配避免误判]
    end
    
    subgraph "SQL注入模式检测模块子模块"
        D1[SQL注释注入检测子模块<br/>检测--和/* */]
        D2[UNION注入检测子模块<br/>检测UNION SELECT]
        D3[危险函数调用检测子模块<br/>检测xp_*函数]
    end
    
    subgraph "CTE语法验证模块子模块"
        F1[WITH子句验证子模块<br/>验证WITH子句是否包含SELECT语句]
        F2[CTE格式验证子模块<br/>验证CTE语法格式是否正确]
    end
    
    subgraph "CTE语法修复模块子模块"
        G1[CTE模式检测子模块<br/>检测缺少WITH关键字的CTE语法模式]
        G2[CTE重构子模块<br/>重构SQL，添加WITH关键字]
    end
    
    A --> B
    B --> C
    C --> C1
    C --> C2
    C --> C3
    C --> D
    D --> D1
    D --> D2
    D --> D3
    D --> E
    E --> F
    F --> F1
    F --> F2
    F --> G
    G --> G1
    G --> G2
    G --> H
    
    style A fill:#e1f5ff
    style B fill:#e1f5ff
    style C fill:#fff4e1
    style D fill:#fff4e1
    style E fill:#e1f5ff
    style F fill:#e1f5ff
    style G fill:#e1f5ff
    style H fill:#e1f5ff
```

## 图6：单词边界匹配原理示意图

```mermaid
graph LR
    subgraph "单词边界匹配原理"
        A[SQL语句示例:<br/>SELECT created_at, deleted_at FROM users]
        B[检测CREATE关键字]
        C[检测DELETE关键字]
    end
    
    subgraph "正则表达式匹配"
        B1[\bCREATE\b]
        C1[\bDELETE\b]
    end
    
    subgraph "匹配结果"
        B2[不匹配created_at<br/>原因: CREATE和d之间没有单词边界<br/>✓ 避免误判]
        C2[不匹配deleted_at<br/>原因: DELETE和d之间没有单词边界<br/>✓ 避免误判]
    end
    
    subgraph "危险SQL示例"
        D[SQL语句:<br/>SELECT * FROM users; DROP TABLE users]
        D1[\bDROP\b]
        D2[匹配DROP关键字<br/>✓ 正确检测]
    end
    
    A --> B
    A --> C
    B --> B1
    C --> C1
    B1 --> B2
    C1 --> C2
    D --> D1
    D1 --> D2
    
    style B2 fill:#ccffcc
    style C2 fill:#ccffcc
    style D2 fill:#ffcccc
```

## 图7：CTE语法修复示例图

```mermaid
flowchart LR
    subgraph "示例1: 单CTE修复"
        A1[原始SQL<br/>缺少WITH关键字]
        A2["`(SELECT province_name, COUNT(*) AS count<br/>FROM schools_list<br/>GROUP BY province_name)<br/>SELECT * FROM school_stats<br/>WHERE count > 10`"]
        A3[修复后SQL]
        A4["`WITH school_stats AS (<br/>    SELECT province_name, COUNT(*) AS count<br/>    FROM schools_list<br/>    GROUP BY province_name<br/>)<br/>SELECT * FROM school_stats<br/>WHERE count > 10`"]
        A1 --> A2
        A2 --> A3
        A3 --> A4
    end
    
    subgraph "示例2: 多CTE修复"
        B1[原始SQL<br/>缺少WITH关键字]
        B2["`SELECT province_name, COUNT(*) AS count<br/>FROM schools_list<br/>GROUP BY province_name<br/>),<br/>city_stats AS (<br/>SELECT city_name, COUNT(*) AS count<br/>FROM schools_list<br/>GROUP BY city_name<br/>)<br/>SELECT * FROM school_stats<br/>WHERE count > 10`"]
        B3[修复后SQL]
        B4["`WITH school_stats AS (<br/>    SELECT province_name, COUNT(*) AS count<br/>    FROM schools_list<br/>    GROUP BY province_name<br/>),<br/>city_stats AS (<br/>    SELECT city_name, COUNT(*) AS count<br/>    FROM schools_list<br/>    GROUP BY city_name<br/>)<br/>SELECT * FROM school_stats<br/>WHERE count > 10`"]
        B1 --> B2
        B2 --> B3
        B3 --> B4
    end
    
    subgraph "修复流程"
        C1[检测缺少WITH关键字的CTE语法]
        C2[提取CTE查询部分<br/>括号内的SELECT语句]
        C3[从主查询的FROM子句中<br/>提取CTE名称]
        C4[重构SQL<br/>添加WITH关键字]
        C1 --> C2
        C2 --> C3
        C3 --> C4
    end
    
    style A2 fill:#ffcccc
    style A4 fill:#ccffcc
    style B2 fill:#ffcccc
    style B4 fill:#ccffcc
    style C4 fill:#ffffcc
```
