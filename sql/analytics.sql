SELECT lifecycle_stage, COUNT(*) AS leads FROM lifecycle GROUP BY lifecycle_stage ORDER BY leads DESC;
SELECT team, priority, COUNT(*) AS leads FROM lifecycle GROUP BY team,priority ORDER BY team,priority;
SELECT COALESCE(SUM(lifetime_value),0) AS renewal_window_lifetime_value FROM lifecycle WHERE in_renewal_window=1;
SELECT source, COUNT(*) AS leads, ROUND(100.0*SUM(CASE WHEN lifecycle_stage IN ('SQL','Opportunity','Service','Win-back','Renewal','Onboarding','Active Customer') THEN 1 ELSE 0 END)/COUNT(*),2) AS sql_or_better_pct FROM lifecycle GROUP BY source ORDER BY sql_or_better_pct DESC;
SELECT lead_id,first_name,last_name,lifetime_value,high_open_tickets FROM lifecycle WHERE lifetime_value>=0 AND high_open_tickets>0 AND lifecycle_stage IN ('Service','Win-back','Renewal','Onboarding','Active Customer') ORDER BY lifetime_value DESC;
