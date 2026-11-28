{# Returns every row where the column is below zero. Zero rows = pass. Nulls are ignored. #}
{% test non_negative(model, column_name) %}
select {{ column_name }}
from {{ model }}
where {{ column_name }} < 0
{% endtest %}
