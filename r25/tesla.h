// Capital 19.32.4 only. Use the same two state bytes that change on native reveal.
// The host additionally checks troop placement because the native deployment
// grid can retain its hidden footprint after a district resume.
static int update_teslas(ClashSession *s, int initial) {
    if (initial) {
        s->tesla_threshold = get_integer(get_number(&runtime.json, s->scenario, "teslaThreshold"), -1);
        if (s->tesla_threshold > 100) return 0;
    }
    if (s->tesla_threshold < 0) return 1;
    void *world = s->context.world;
    void *score = read_pointer(world, 0x40);
    if (!score) return 0;
    int all = read_integer(score, SCORE_DESTRUCTION) >= s->tesla_threshold;
    if (!initial && !all) return 1;
    void *home = active_objects(world);
    if (!home) return 0;
    void *vec = read_pointer(home, 0);
    int n = visible_vector(vec);
    void **buildings = n ? read_pointer(vec, 0) : NULL;
    for (int i = 0; i < n; ++i) {
        unsigned char *b = buildings[i];
        void *data = b ? read_pointer(b, 0x18) : NULL;
        if (!data || read_integer(data, 0x18) != 63000035) continue;
        void *health = read_pointer(b, 0x48);
        if (!health) return 0;
        int hp = read_integer(health, 0x20);
        if (hp > 0 && (all || hp < read_integer(health, 0x1c))) {
            b[0x167] = 0; // targetable
            b[0x171] = 0; // shown
        }
    }
    if (all) s->tesla_threshold = -1;
    return 1;
}
