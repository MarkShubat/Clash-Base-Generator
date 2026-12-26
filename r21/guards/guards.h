// Guard slots in the pinned 19.32.4 district simulation. All HP in hundredths.
static int restore_guards(ClashSession *session, int tick) {
    if (tick != 4 && tick != 68) return 1;
    const GameArray *rows = get_array(&runtime.json, session->scenario, "districtGuards");
    if (!rows || !rows->count) return 1;
    if (rows->count < 0 || rows->count > 100) return 0;
    void *home = active_objects(session->context.world);
    if (!home) return 0;
    void *units = read_pointer(home, 8), *buildings = read_pointer(home, 0);
    int n = visible_vector(units), m = visible_vector(buildings);
    if (!m) return 0;
    void **actors = n ? read_pointer(units,0) : NULL, **posts = read_pointer(buildings,0);
    for (int i=0; i<rows->count; ++i) {
        GameObject *row = rows->items[i];
        if (!row || ((int32_t (COC_ABI *)(void *))vtable(row)[2])(row) != 2) return 0;
#define FIELD(k) get_integer(get_number(&runtime.json, row, k), -1)
        if (FIELD("tick") != tick) continue;
        int hp=FIELD("hp"), type=FIELD("type"), id=FIELD("id");
        int x=FIELD("x"), y=FIELD("y"), remove=FIELD("remove");
        if (hp<0 || (type!=76000005 && type!=76000020 && type!=76000035)) return 0;
        void *post=NULL;
        for (int j=0; j<m; ++j)
            if (posts[j] && read_integer(posts[j],0x30)==id) post=posts[j];
        // An early strike may have already destroyed the post before slot two.
        if (!post) continue;
        void *unit=NULL;
        for (int j=n-1; j>=0; --j) {
            void *a=actors[j];
            if (!a || read_integer(a,0x20)!=x || read_integer(a,0x24)!=y) continue;
            void *data=read_pointer(a,0x18), *h=read_pointer(a,0x48);
            if (data && read_integer(data,0x18)==type && h && read_integer(h,0x14)==1) {
                unit=a;
                break;
            }
        }
        if (!unit) return 0;
        void *health=read_pointer(unit,0x48);
        if (hp>read_integer(health,0x1c)) return 0;
        *(int32_t *)((char *)health+0x20)=hp;
        if (remove) {
            void *h=read_pointer(post,0x48);
            if (!h) return 0;
            *(int32_t *)((char *)h+0x20)=0;
        }
#undef FIELD
    }
    return 1;
}
