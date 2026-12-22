# Measurement results (2026-12-22)

Held-out testbed (written blind): Django 5.2 app with 4 resources (order, customer, product, shipment), PostgreSQL 16, 8 V2 changes (6 rollback-incompatible, 2 safe controls).
Ground truth confirmed for every scenario with a witness input (results/ground_truth.json).

## Per scenario

| Scenario | Category | Incompatible | A1 django-migration-linter | A2 Squawk | A = A1 or A2 | B fixed-data rollback | C = A + B | B failing steps |
|---|---|---|---|---|---|---|---|---|
| H0_product_backorder_stock | value_range | **yes** | no | no | no | no | no | - |
| H1_shipment_estimated_delivery | control | no | no | no | no | no | no | - |
| H2_customer_email_plus_subdomain | format_requirement | **yes** | no | no | no | no | no | - |
| H3_order_total_kurus | semantic | **yes** | no | no | no | **yes** | **yes** | value |
| H4_shipment_branch_pickup | null_absent | **yes** | no | no | no | no | no | - |
| H5_customer_birth_year_floor | control | no | no | no | no | no | no | - |
| H6_product_vat_rate | schema_structure | **yes** | **yes** | no | **yes** | **yes** | **yes** | create |
| H7_order_campaign_release | multi_change | **yes** | no | no | no | no | no | - |

## Summary

| Method | Detected (TP) | Missed (FN) | False positive | Detection rate | Total time (s) |
|---|---|---|---|---|---|
| A1 django-migration-linter | 1 | 5 | 0 | 1/6 (17%) | (in A) |
| A2 Squawk | 0 | 6 | 0 | 0/6 (0%) | (in A) |
| A static (A1 or A2) | 1 | 5 | 0 | 1/6 (17%) | 8.8 |
| B fixed-data rollback test | 2 | 4 | 0 | 2/6 (33%) | 39.1 |
| C = A + B | 2 | 4 | 0 | 2/6 (33%) | 48.0 |

## Method R: random, schema-based (Hypothesis), 20 generated inputs per run, 10 seeds

R is counted as detected when the majority of seeds detect the problem.

| Scenario | Incompatible | Seeds detecting | Mean first detecting input | Mean inputs rejected by V2 | Time per run (s) |
|---|---|---|---|---|---|
| H0_product_backorder_stock | **yes** | 5/10 | 5.8 | 1.9/20 | 10.0 |
| H1_shipment_estimated_delivery | no | 0/10 | - | 5.9/20 | 9.6 |
| H2_customer_email_plus_subdomain | **yes** | 10/10 | 6.9 | 2.1/20 | 9.1 |
| H3_order_total_kurus | **yes** | 6/10 | 5.3 | 2.1/20 | 9.5 |
| H4_shipment_branch_pickup | **yes** | 8/10 | 5.8 | 2.5/20 | 9.6 |
| H5_customer_birth_year_floor | no | 0/10 | - | 1.9/20 | 8.8 |
| H6_product_vat_rate | **yes** | 10/10 | 1 | 3.6/20 | 9.1 |
| H7_order_campaign_release | **yes** | 0/10 | - | 1.9/20 | 9.4 |

R summary: detected (majority) 5/6, false positive 0, mean per-seed detection rate on incompatible scenarios 65%, control scenario flagged in 0/20 seeds, total time 750 s.

## Method P1: change-aware data generation, original rules (frozen before the extended testbed)

Deterministic: one run per scenario. Inputs are generated only for the elements whose digest changed.

| Scenario | Incompatible | Change types found | Inputs generated | First detecting input | Detected | Rejected by V2 | Analysis (s) | Total (s) |
|---|---|---|---|---|---|---|---|---|
| H0_product_backorder_stock | **yes** |  | 0 | - | no | 0 | 3.1 | 8.3 |
| H1_shipment_estimated_delivery | no | code_change, structural_add_nullable | 5 | - | no | 1 | 2.8 | 7.6 |
| H2_customer_email_plus_subdomain | **yes** | format | 1 | 1 | **yes** | 0 | 3.3 | 8.1 |
| H3_order_total_kurus | **yes** | code_change | 4 | 1 | **yes** | 0 | 2.9 | 7.7 |
| H4_shipment_branch_pickup | **yes** | code_change, other_field_change | 4 | - | no | 0 | 2.7 | 8.3 |
| H5_customer_birth_year_floor | no |  | 0 | - | no | 0 | 3.1 | 8.0 |
| H6_product_vat_rate | **yes** | code_change, structural_add_not_null | 5 | 1 | **yes** | 1 | 3.0 | 8.0 |
| H7_order_campaign_release | **yes** | code_change | 4 | - | no | 0 | 2.9 | 8.2 |

P1 summary: detected 3/6, false positive 0, inputs written by V2 per scenario 0-5 (total 23), mean first detecting input (detected scenarios) 1.0, total time 64 s.

Manifest integrity (Merkle tree, RFC 6962 hashing; Ed25519 signature): leaves per version 37-39, changed leaves per scenario 1-4, inclusion proof length 4-6 hashes, all proofs verified: True, modified manifest rejected 8/8, modified signature rejected 8/8, mean sign 0.52 ms and verify 0.44 ms per scenario (two manifests).

Ablation (P1 without tracking service/view code, contract fields only): detected 2/6, missed: H0_product_backorder_stock, H3_order_total_kurus, H4_shipment_branch_pickup, H7_order_campaign_release, false positive: none.

## Method P2: change-aware data generation with numeric-range and code-rule rules

Deterministic: one run per scenario. Inputs are generated only for the elements whose digest changed.

| Scenario | Incompatible | Change types found | Inputs generated | First detecting input | Detected | Rejected by V2 | Analysis (s) | Total (s) |
|---|---|---|---|---|---|---|---|---|
| H0_product_backorder_stock | **yes** | value_range_numeric | 2 | 1 | **yes** | 0 | 2.9 | 7.6 |
| H1_shipment_estimated_delivery | no | code_change, structural_add_nullable | 5 | - | no | 1 | 2.9 | 8.3 |
| H2_customer_email_plus_subdomain | **yes** | format | 1 | 1 | **yes** | 0 | 3.5 | 8.2 |
| H3_order_total_kurus | **yes** | code_change | 4 | 1 | **yes** | 0 | 2.7 | 7.5 |
| H4_shipment_branch_pickup | **yes** | code_change, other_field_change | 4 | - | no | 0 | 2.8 | 7.4 |
| H5_customer_birth_year_floor | no | other_field_change | 1 | - | no | 0 | 2.8 | 7.7 |
| H6_product_vat_rate | **yes** | code_change, structural_add_not_null | 5 | 1 | **yes** | 1 | 2.9 | 7.8 |
| H7_order_campaign_release | **yes** | code_change, code_rule_constant | 8 | - | no | 3 | 2.9 | 7.8 |

P2 summary: detected 4/6, false positive 0, inputs written by V2 per scenario 1-8 (total 30), mean first detecting input (detected scenarios) 1.0, total time 62 s.

Manifest integrity (Merkle tree, RFC 6962 hashing; Ed25519 signature): leaves per version 37-39, changed leaves per scenario 1-4, inclusion proof length 4-6 hashes, all proofs verified: True, modified manifest rejected 8/8, modified signature rejected 8/8, mean sign 0.34 ms and verify 0.37 ms per scenario (two manifests).

Ablation (P2 without tracking service/view code, contract fields only): detected 3/6, missed: H3_order_total_kurus, H4_shipment_branch_pickup, H7_order_campaign_release, false positive: none.

## Method B': django-test-migrations (existing tool, used as designed)

Same fixed data as B; forward migration, then reverse migration (schema rollback), rows checked with the V1 historical models. Application code is not executed.

| Scenario | Incompatible | Detected | Failing steps | Note |
|---|---|---|---|---|
| H0_product_backorder_stock | **yes** | no | - |  |
| H1_shipment_estimated_delivery | no | no | - |  |
| H2_customer_email_plus_subdomain | **yes** | no | - |  |
| H3_order_total_kurus | **yes** | no | - |  |
| H4_shipment_branch_pickup | **yes** | no | - |  |
| H5_customer_birth_year_floor | no | no | - |  |
| H6_product_vat_rate | **yes** | no | - |  |
| H7_order_campaign_release | **yes** | no | - | no new migration |

B' summary: detected 0/6, false positive 0, total time 26 s.

Sanity check (witness input added to the V2 data, not a method result): detected 3/6 (H0_product_backorder_stock, H2_customer_email_plus_subdomain, H4_shipment_branch_pickup), false positive: none.

## Comparison of all methods

| Method | Detected | False positive | Inputs written by V2 per scenario | Deterministic | Total time (s) |
|---|---|---|---|---|---|
| A static | 1/6 | 0 | 0 (no run) | yes | 9 |
| B fixed data | 2/6 | 0 | 8 | yes | 39 |
| B' django-test-migrations | 0/6 | 0 | 8 | yes | 26 |
| C = A + B | 2/6 | 0 | 8 | yes | 48 |
| R random (20 inputs x 10 seeds) | 5/6 | 0 | 20 | no | 750 |
| P1 change-aware (original rules) | 3/6 | 0 | 0-5 | yes | 64 |
| P2 change-aware | 4/6 | 0 | 1-8 | yes | 62 |

Missed even by C: H0_product_backorder_stock, H2_customer_email_plus_subdomain, H4_shipment_branch_pickup, H7_order_campaign_release
