vec4 window(vec2 uv) {
    // Warp uses an 8px radius; include its antialiased edge.
    const float radius = 9.0;
    vec2 edge = min(uv, vec2(1.0) - uv) * umbriel_size;

    if (edge.x >= radius || edge.y >= radius ||
        length(vec2(radius) - edge) < radius - 0.5) {
        return umbriel_sample(uv);
    }

    // Extend the nearest straight edge into the cutout without losing its stroke.
    vec2 inset = vec2(radius) / umbriel_size;
    vec2 sample_uv = clamp(uv, inset, vec2(1.0) - inset);
    if (edge.x < edge.y) {
        sample_uv.x = uv.x;
    } else {
        sample_uv.y = uv.y;
    }
    return umbriel_sample(sample_uv);
}
