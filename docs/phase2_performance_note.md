# What happened when we added a date index

For our monthly query, we only considered those visits which have their starting year as 2026. Out of a total of 5,059 visits, 366 visits fall into this category, which equals 7.23%. We used a B-tree index on the column `encounter_date` to see how this can be done by PostgreSQL. We found out that we get the same result of 248 rows and a total base cost of $42,660.38 in both scenarios.

## Our setup

 Our PostgreSQL version is 18.6 and Python version 3.12.14. After the data was loaded, we executed the `ANALYZE` command on all three tables. In both versions, the same SQL, connection, and repeatable-read snapshot were used. Share locks were set to ensure that the data in the tables would not be modified.

| Table | Rows | Table data | Total size before the index |
| --- | ---: | ---: | ---: |
| `fact_encounters` | 5,059 | 624 KiB | 632 KiB |
| `dim_organizations` | 267 | 32 KiB | 40 KiB |
| `dim_patients` | 111 | 8 KiB | 16 KiB |

To begin with, we performed the measurement of the query performance using the fact table without the index. After that, the script generated the index that required 120 KiB of space. The overall size of the fact table became 752 KiB.

```sql
CREATE INDEX phase2_trial_encounter_date_idx
ON analytics.fact_encounters (encounter_date);
```

In both cases, we executed the query once before collecting the statistics to warm up. Then, we collected five plans using `EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)`. The numbers in the table are the execution time provided by PostgreSQL. In all cases, planning time, index creation, and data transfer to the client are excluded. We let PostgreSQL choose a scan type on its own without touching any of the caches.

## How PostgreSQL found the rows

In the first plan, PostgreSQL scanned the whole fact table and eliminated 4,693 rows that do not satisfy the date predicate. PostgreSQL put 267 organisations in the hash table and performed a join by ID between those organisations and 366 visits. Afterwards, PostgreSQL sorted the matching records and grouped them on the basis of month and organisation. [Five plans before the index](../evidence/phase2/recorded/performance/plans_baseline.json)

With the addition of the index, PostgreSQL performed a bitmap index scan to find matching records. Afterwards, a bitmap heap scan was done to fetch the records needed. These records could be found on 62 pages of 78 data pages. All the other operations such as hash join, sort, and group were similar to the previous plan. [Five plans with the index](../evidence/phase2/recorded/performance/plans_indexed.json)

| Step in both plans | Rows PostgreSQL expected | Rows it found |
| --- | ---: | ---: |
| Visits in the date range | 363 | 366 |
| Organisations read | 267 | 267 |
| Visits after the join | 363 | 366 |
| Month and organisation groups | 363 | 248 |

Every step was done only one time. The difference between the estimated number and the actual number was only three rows. As for the final partitions, the difference between the estimated number and the actual number was about 46%. There may be several visits in the same month in the same organization. As for the first partition in every version, sorting consumed 53 KiB, while hashing required one batch of 29 KiB.

## Our timings

| Version | Five times in ms | Median in ms | Mean in ms |
| --- | --- | ---: | ---: |
| Before index | 2.258, 2.717, 1.871, 1.382, 1.523 | 1.871 | 1.9502 |
| With date index | 1.897, 1.523, 1.548, 1.554, 1.566 | 1.554 | 1.6176 |

The time median decreased by 0.317 ms, which is about 17% in this run. The time ranges overlap. Our test had only 5,059 requests and the query times are only in a few milliseconds. Plus, the indexed query is executed second each time. More data and time measurements are required for proper evaluation of the index performance.

Our server had 50 shared buffer pages, each having 8 KiB of memory. So, the total shared memory was 400 KiB. The fact table was larger than this value. In the first baseline plan, there were 16 shared hits and 66 reads on the topmost level. In the first indexed plan, there were 3 shared hits and 66 reads. This includes the levels below. There is a chance that Windows was storing some of the pages in its own cache. Other parameters: work_mem=4096 kB, effective_cache_size=4 GiB, random_page_cost=4 and seq_page_cost=1. Settings and results saved · PostgreSQL EXPLAIN guide.

The same rows were obtained in the same order in both cases, and the hashes for those rows matched. The fact table hash was matching the previous one as well. Finally, the script rolled back the trial index and confirmed that the index was dropped. We can repeat the same test using the whole sample following the instructions for the Windows run. Run guide
