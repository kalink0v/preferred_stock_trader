# Milestone 15.8 Yield Coverage Report

- Total securities with calculated metrics: **691**
- Batch refresh before report: processed=691, updated=691, created=0, skipped=0

### Overall Coverage

| Metric | Non-Null | Null | Coverage |
|---|---:|---:|---:|
| CY | 679 | 12 | 98.26% |
| YTC Simple | 239 | 452 | 34.59% |
| YTC XIRR | 235 | 456 | 34.01% |
| YTC30 | 691 | 0 | 100.00% |
| Dividends Until Call | 239 | 452 | 34.59% |
| YTM Simple | 222 | 469 | 32.13% |
| YTM XIRR | 222 | 469 | 32.13% |
| Dividends Until Maturity | 232 | 459 | 33.57% |
| YT30 | 665 | 26 | 96.24% |
| Dividends Until 30 Days | 624 | 67 | 90.30% |
| YTW | 685 | 6 | 99.13% |

### Coverage by rate_type = Fix

| Metric | Non-Null | Null | Coverage |
|---|---:|---:|---:|
| CY | 492 | 2 | 99.60% |
| YTC Simple | 174 | 320 | 35.22% |
| YTC XIRR | 170 | 324 | 34.41% |
| YTC30 | 494 | 0 | 100.00% |
| Dividends Until Call | 174 | 320 | 35.22% |
| YTM Simple | 180 | 314 | 36.44% |
| YTM XIRR | 180 | 314 | 36.44% |
| Dividends Until Maturity | 182 | 312 | 36.84% |
| YT30 | 487 | 7 | 98.58% |
| Dividends Until 30 Days | 491 | 3 | 99.39% |
| YTW | 493 | 1 | 99.80% |

### Coverage by rate_type = Fix-Float

| Metric | Non-Null | Null | Coverage |
|---|---:|---:|---:|
| CY | 53 | 0 | 100.00% |
| YTC Simple | 21 | 32 | 39.62% |
| YTC XIRR | 21 | 32 | 39.62% |
| YTC30 | 53 | 0 | 100.00% |
| Dividends Until Call | 21 | 32 | 39.62% |
| YTM Simple | 3 | 50 | 5.66% |
| YTM XIRR | 3 | 50 | 5.66% |
| Dividends Until Maturity | 3 | 50 | 5.66% |
| YT30 | 53 | 0 | 100.00% |
| Dividends Until 30 Days | 24 | 29 | 45.28% |
| YTW | 53 | 0 | 100.00% |

### Coverage by rate_type = Fix-Reset

| Metric | Non-Null | Null | Coverage |
|---|---:|---:|---:|
| CY | 24 | 1 | 96.00% |
| YTC Simple | 22 | 3 | 88.00% |
| YTC XIRR | 22 | 3 | 88.00% |
| YTC30 | 25 | 0 | 100.00% |
| Dividends Until Call | 22 | 3 | 88.00% |
| YTM Simple | 3 | 22 | 12.00% |
| YTM XIRR | 3 | 22 | 12.00% |
| Dividends Until Maturity | 3 | 22 | 12.00% |
| YT30 | 25 | 0 | 100.00% |
| Dividends Until 30 Days | 24 | 1 | 96.00% |
| YTW | 25 | 0 | 100.00% |

### Coverage by rate_type = Float

| Metric | Non-Null | Null | Coverage |
|---|---:|---:|---:|
| CY | 12 | 1 | 92.31% |
| YTC Simple | 0 | 13 | 0.00% |
| YTC XIRR | 0 | 13 | 0.00% |
| YTC30 | 13 | 0 | 100.00% |
| Dividends Until Call | 0 | 13 | 0.00% |
| YTM Simple | 0 | 13 | 0.00% |
| YTM XIRR | 0 | 13 | 0.00% |
| Dividends Until Maturity | 0 | 13 | 0.00% |
| YT30 | 13 | 0 | 100.00% |
| Dividends Until 30 Days | 0 | 13 | 0.00% |
| YTW | 13 | 0 | 100.00% |

### Coverage by rate_type = NULL

| Metric | Non-Null | Null | Coverage |
|---|---:|---:|---:|
| CY | 96 | 8 | 92.31% |
| YTC Simple | 22 | 82 | 21.15% |
| YTC XIRR | 22 | 82 | 21.15% |
| YTC30 | 104 | 0 | 100.00% |
| Dividends Until Call | 22 | 82 | 21.15% |
| YTM Simple | 36 | 68 | 34.62% |
| YTM XIRR | 36 | 68 | 34.62% |
| Dividends Until Maturity | 42 | 62 | 40.38% |
| YT30 | 87 | 17 | 83.65% |
| Dividends Until 30 Days | 83 | 21 | 79.81% |
| YTW | 99 | 5 | 95.19% |

### Coverage by rate_type = Special

| Metric | Non-Null | Null | Coverage |
|---|---:|---:|---:|
| CY | 2 | 0 | 100.00% |
| YTC Simple | 0 | 2 | 0.00% |
| YTC XIRR | 0 | 2 | 0.00% |
| YTC30 | 2 | 0 | 100.00% |
| Dividends Until Call | 0 | 2 | 0.00% |
| YTM Simple | 0 | 2 | 0.00% |
| YTM XIRR | 0 | 2 | 0.00% |
| Dividends Until Maturity | 2 | 0 | 100.00% |
| YT30 | 0 | 2 | 0.00% |
| Dividends Until 30 Days | 2 | 0 | 100.00% |
| YTW | 2 | 0 | 100.00% |

### Top Symbols by Missing Yield Fields

| Symbol | Missing Fields (out of 11) |
|---|---:|
| CCZ | 10 |
| CICC | 10 |
| PHXEp | 10 |
| SRJN | 10 |
| STRRP | 10 |
| JBK | 9 |
| ETpI | 8 |
| LBRDP | 8 |
| MSpA | 8 |
| SATA | 8 |
| STRC | 8 |
| ACRpC | 7 |
| ADAMM | 7 |
| AGNCM | 7 |
| AGNCN | 7 |
| AGNCO | 7 |
| AGNCP | 7 |
| BACpE | 7 |
| BMLpG | 7 |
| BMLpH | 7 |
| BMLpJ | 7 |
| BMLpL | 7 |
| CHMIpB | 7 |
| CIMpB | 7 |
| CIMpC | 7 |
