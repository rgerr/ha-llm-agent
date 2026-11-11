# Templates
> Jinja templates: reading states and attributes, numbers, time, filters, and safe defaults.

Templates go in strings: `"{{ ... }}"`. They work in template triggers and conditions, in
`data` of actions, and in template helpers.

```jinja
{{ states('sensor.outdoor_temperature') }}          {# the state, always a string #}
{{ states('sensor.outdoor_temperature') | float(0) }}  {# as a number, 0 if unavailable #}
{{ is_state('light.kitchen', 'on') }}
{{ state_attr('climate.living_room', 'current_temperature') }}
{{ is_state_attr('media_player.tv', 'source', 'HDMI 1') }}
{{ now().hour >= 22 }}
{{ (now() - states.binary_sensor.door.last_changed).total_seconds() > 600 }}
{{ as_timestamp(states('sensor.next_alarm')) - as_timestamp(now()) }}
{{ states.light | selectattr('state', 'eq', 'on') | map(attribute='entity_id') | list }}
{{ area_entities('kitchen') }}
{{ area_entities('kitchen') | select('match', 'light.') | list }}  {# the lights in an area #}
{{ area_id('light.kitchen') }}   {# the area of an entity, or of its device #}
{{ area_name('light.kitchen') }}
{{ expand('group.downstairs') | map(attribute='name') | join(', ') }}
{{ trigger.to_state.state }}      {# in automations: what fired #}
{{ value | round(1) }}
```

Rules:
- Always give number filters a default: `float(0)`, `int(0)`. Unavailable sensors
  otherwise break the template.
- States are strings: compare with `'on'`, not `true`.
- `states('x')` returns `unknown` for a missing entity; check the id with `search_entities`.
- Areas are in the entity and device registry, not in the state: there is no `area_id`
  attribute, so `state_attr(x, 'area_id')` and `selectattr('attributes.area_id', ...)` find
  nothing. Use `area_id(entity)`, `area_name(entity)` or `area_entities(area)`, never
  `attributes.area_id`. For "indoors" or "inside", leave out the outdoor areas (garden,
  driveway, terrace) explicitly; list the areas first with `list_areas`.
- Test a template with `render_template` before saving it.
