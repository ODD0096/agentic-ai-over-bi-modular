SELECT h.period_id, c.entity AS entity_id, sum(h.headcount) AS headcount, round(sum(h.fte), 2) AS fte, sum(h.vacancies) AS vacancies
FROM canon.fact_hr_headcount h JOIN canon.dim_cost_centre c ON c.id = h.cost_centre_id WHERE h.period_id = $period GROUP BY ALL ORDER BY 2;
