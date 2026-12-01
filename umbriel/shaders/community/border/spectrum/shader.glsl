// Fixed green → blue → purple gradient around the window ring.
// Angle maps once around the perimeter; purple blends back into green.
vec4 border(vec2 uv) {
  float angle = atan(uv.y - 0.5, uv.x - 0.5);
  float t = fract(angle / 6.28318530718 + 0.5);

  vec3 green = vec3(0.20, 0.88, 0.48);
  vec3 blue = vec3(0.28, 0.55, 1.00);
  vec3 purple = vec3(0.72, 0.36, 0.98);

  vec3 color;
  if (t < 0.333333) {
    color = mix(green, blue, t * 3.0);
  } else if (t < 0.666667) {
    color = mix(blue, purple, (t - 0.333333) * 3.0);
  } else {
    color = mix(purple, green, (t - 0.666667) * 3.0);
  }

  float ring = umbriel_sample(uv).a;
  float d = max(umbriel_border_distance(uv), 0.0);
  float alpha = max(ring, exp(-d / 4.0) * 0.25 * ring);

  return vec4(color * alpha, alpha);
}
