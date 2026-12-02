# Our three questions about patient visits

In our Synthea dataset, all the encounters were treated as one visit each. The cost values used in this analysis are all base encounter costs in USD.

## How many visits did each organisation have each month, and what did they cost?

We classified the visits in 2026 according to organisation ID and the month during which the visit began (in UTC). We found **366 visits** whose base price totalled **$42,660.38**. This dataset consists of 248 rows, with each row representing a single organisation in a single month with visits. October is the latest month in the dataset, and thus, the above statistics are only partial of the year 2026. [Monthly visits and costs](../sql/01_organization_monthly.sql)

## What was the average cost and length of a visit by class and gender?

For the calculation of average cost, all the visits were included but for the average duration, only visits which had stop time were included. There were a total of 1,427 ambulatory visits for patients with gender as `F` which had an average cost of **$108.77 per visit** and average duration of **71.64 minutes**. In all, there are 10 encounter classes, giving 19 class and gender rows with 5,059 visits and total base cost is $609,964.59.

## Which patients had the highest total visit costs at each organisation?

The cost per visit of each patient within each organisation was calculated. The top three cost amounts were retrieved using the `DENSE_RANK()` function, and the total number of patients with the same cost amounts was also taken into account. Thus, **340 patient-organisation pairs in 232 organisations** were found. [Patient cost ranking](../sql/03_patient_cost_ranking.sql)
