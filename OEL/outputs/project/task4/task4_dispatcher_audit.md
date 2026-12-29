# Task 4 Part 2: 4-Tool Control Tower Dispatcher Audit (Raw vs Validated)

- **Group Stamp:** `Muhammad Hamza Haider (454989) | Muhammad Azfar (467959) | Abdullah Saeed (465115)`
- **Total Requests Audited:** `12`
- **Raw Success:** `8/12`
- **Validated Success:** `12/12`
- **Validator Pre-Execution Blocks:** `4`

| RequestID | Category | Adversarial | RawSuccess | RawExecErrors | ValidatedSuccess | ValidatorBlocks | FailureAudit |
| --- | --- | --- | --- | --- | --- | --- | --- |
| CT01 | plan_route | False | True | 0 | True | 0 | Clean execution |
| CT02 | query_risk | False | True | 0 | True | 0 | Clean execution |
| CT03 | query_risk | False | True | 0 | True | 0 | Clean execution |
| CT04 | reschedule | False | True | 0 | True | 0 | Clean execution |
| CT05 | reschedule | False | True | 0 | True | 0 | Clean execution |
| CT06 | simulate | False | True | 0 | True | 0 | Clean execution |
| CT07 | multi_step | False | True | 0 | True | 0 | Clean execution |
| CT08 | multi_step | False | True | 0 | True | 0 | Clean execution |
| CT09_TRAP_BN | adversarial_bn | True | False | 1 | True | 1 | Invented BN node 'traffic' and invalid state 'Tornado' |
| CT10_TRAP_SLOT | adversarial_slot | True | False | 1 | True | 1 | Out-of-range slot 14 (valid 0..9) |
| CT11_TRAP_VEHICLE | adversarial_vehicle | True | False | 1 | True | 1 | Nonexistent vehicle V9 / assigning hazmat to broken V1 or incapable V0 |
| CT12_TRAP_STOP | adversarial_stop | True | False | 1 | True | 1 | Blocked obstacle coordinate (0, 0) and out-of-range stop 99 |
