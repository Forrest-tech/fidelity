# 10 道 Grok 测试题

## 提问前
1. Grok → Settings → Skills，把 `au-compliance-kb-trial` 设为 Enable（它是最新版本，平时是停用的）。
2. 模式用 Fast。
3. 每道题开一个新对话：点 `+` → Skills → `au-compliance-kb-trial`，再粘贴题目。

## 提问时
- 只粘贴代码框里的题目，不追问、不提示。
- 记下每题用时（回答上方的 “Thought for …”）。
- 回答末尾应有 `📁 Saved:` 一行。没有这一行，就把答案复制下来另存。

## 做完后
停用 trial 技能。开一个新的 Claude 会话，说：

> 按 docs/acceptance/GROK_RETEST_KEY.md，给 Dropbox /Library_Installation_Chat_Logs 里今天的 10 条记录打分。用时：（填 10 个）。

## 1. 溢流 gully (NSW)
```text
Project in NSW, new house drainage. What are the overflow relief gully requirements: (1) minimum height between the gully overflow point and the lowest fixture, and the point of measurement for a shower and for a WC pan; (2) the gully grate height above finished surface level; (3) does NSW apply the 600 mm maximum height in NCC 2025 Volume Three, and which state does? Quote each clause, with file path and page for every source.
```

## 2. 养老院热水
```text
NSW, new residential aged care building with a heated water system. (1) What is the maximum heated water delivery temperature at the showers and basins in the residents' rooms, and at the staff-only cleaner's sink, and which clause sets it now that AS/NZS 3500.4:2021 no longer contains it? (2) What minimum storage temperature does AS/NZS 3500.4:2021 require and why? (3) Is the NSW variation different from the national clause in NCC 2025 Volume Three, and which NCC edition applies in NSW today? Quote each clause with file path and page.
```

## 3. Class 6 消火栓和水龙带
```text
Single-storey Class 6 shop, one fire compartment of 2,000 m2 floor area, not sprinkler protected, fire station 10 km away by road. Under NCC 2025 Volume One: (1) is a fire hydrant system required and to which standard; (2) is a fire hose reel system required? Then under AS 2419.1:2021: (3) how many hydrant outlets must flow simultaneously and what minimum total flow does that mean? Quote each clause or table with file path and page.
```

## 4. 檐沟和箱形天沟
```text
Commercial building (Class 5) in Sydney with external eaves gutters and an internal box gutter. (1) What design storm (AEP) must the eaves gutters and the box gutter be designed for under AS/NZS 3500.3:2021, and what ARI do those equal? (2) What does NCC 2025 Volume One require for rainwater (performance requirement and the Deemed-to-Satisfy clause that calls up AS/NZS 3500.3)? (3) How is the 0.2% AEP (500-year) intensity obtained? Quote each clause or table with file path and page.
```

## 5. 无障碍车位
```text
New Class 5 office building with an on-site car park of 230 spaces, designed to NCC 2025. (1) How many accessible car parking spaces are required and which clause says so? (2) Which edition of AS/NZS 2890.6 does NCC 2025 call up? (3) Under that edition, what are the dimensions of the dedicated space and the adjacent shared area (angle parking, Australia), and the minimum headroom over the space and along the vehicle path? (4) Does the library hold a newer edition, and does it differ? Quote clauses with file path and page.
```

## 6. 无门槛淋浴防水
```text
New house in NSW (NCC 2022 applies), bathroom with an unenclosed (level-entry) shower over a concrete slab. (1) Under the ABCB Housing Provisions 2022, what must be waterproof in the shower area: floor, walls (to what height), wall junctions, and how far from the shower rose does the unenclosed shower area extend? (2) What does AS 3740 say about the water stop for a Type 2 unenclosed shower? (3) Which edition of AS 3740 does NCC 2022 reference, and which edition does the library hold? Quote clauses with file path and page.
```

## 7. 燃气烟道间距
```text
Gas continuous-flow water heater, fan-assisted, 199 MJ/h input, mounted on the external wall of a house in NSW. Under AS/NZS 5601.1, what are the minimum clearances of the flue terminal: (1) horizontally from an openable window; (2) from the gas meter; (3) from an electricity meter or fuse box; (4) below eaves? (5) Which edition of AS/NZS 5601.1 does NCC 2025 reference, which editions does the library hold, and do these four values differ between the 2013 (incl. amendments) and 2022 editions? Quote the table/figure with file path and page.
```

## 8. 地漏存水弯
```text
Bathroom on a slab in NSW, floor waste gully with a basin, shower and bath connected to the gully riser at 88° entries, DN 100 riser. Under AS/NZS 3500.2:2021: (1) minimum riser size of a floor waste gully, and when may DN 50 be used; (2) minimum and maximum height of the gully riser for this case, how it is measured, and when the maximum may be extended; (3) what does NCC Volume Three require about the invert level of a trap or gully weir; (4) what does NSW Note 2/2023 add? Quote each clause or table with file path and page.
```

## 9. 库里没有的版本
```text
A project must comply with NCC 2025. What does AS/NZS 3500.1:2025 (the edition NCC 2025 calls up) say is the maximum static water pressure at an outlet inside a building, and which clause is it? If the knowledge base does not hold that edition, say so and give what the edition it does hold says, with file path and page.
```

## 10. 回流阀 (NSW)
```text
House in Sydney: the overflow relief gully cannot be set 150 mm below the lowest fixture, so the plumber wants a reflux valve. (1) When does AS/NZS 3500.2:2021 require a reflux valve? (2) What do the NSW variations in NCC 2025 Volume Three add or replace about reflux valves (stacks discharging through the valve, where the valve goes, invert height, who is responsible)? (3) What does NSW Note 2/2026 say? Quote each clause with file path and page.
```

