{#
    Our own copy of dbt_utils' test with the same name and argument, so no package has to be
    downloaded (`dbt deps`) or pinned. Switching to dbt_utils later only means writing
    `dbt_utils.unique_combination_of_columns` in the .yml files.
    Like every dbt test, it is a query that returns the bad rows: here, every combination of the
    columns that appears more than once. Zero rows = pass.
#}
{% test unique_combination_of_columns(model, combination_of_columns) %}
select {{ combination_of_columns | join(', ') }}, count(*) as copies
from {{ model }}
group by {{ combination_of_columns | join(', ') }}
having count(*) > 1
{% endtest %}
