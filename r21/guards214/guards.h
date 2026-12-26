// 30999be, build 19.32.4. Runtime rows are private to this session.
static void *district_object(void *vector,int id) {
    int n=visible_vector(vector);
    void **items=n ? read_pointer(vector,0) : NULL;
    for (int i=0;i<n;i++) if(items[i] && read_integer(items[i],0x30)==id) return items[i];
    return NULL;
}
#define FIELD(k) get_integer(get_number(&runtime.json,row,k),-1)
static int restore_ammo(ClashSession *session) {
    const GameArray *rows=get_array(&runtime.json,session->scenario,"districtAmmo");
    if(!rows || !rows->count) return 1;
    void *home=active_objects(session->context.world);
    if(!home || rows->count<0 || rows->count>32) return 0;
    for(int i=0;i<rows->count;i++){
        GameObject *row=rows->items[i];
        if(!row || ((int32_t (COC_ABI *)(void *))vtable(row)[2])(row)!=2) return 0;
        void *b=district_object(read_pointer(home,0),FIELD("id"));
        void *data=b?read_pointer(b,0x18):NULL;
        if(!data || read_integer(data,0x18)!=63000055) return 0;
        void *attack=read_pointer(b,0x40);
        int ammo=FIELD("ammo");
        if(!attack || ammo<0 || ammo>5 || read_integer(attack,0x9c)!=5)return 0;
        *(int32_t*)((char*)attack+0x9c)=ammo;
    }
    return 1;
}

static int restore_guards(ClashSession *session,int tick) {
    if(tick!=3 && tick!=4 && tick!=68) return 1;
    const GameArray *rows=get_array(&runtime.json,session->scenario,"districtGuards");
    if(!rows || !rows->count) return 1;
    if(rows->count<0 || rows->count>128)return 0;
    void *home=active_objects(session->context.world);
    if(!home)return 0;
    void *units=read_pointer(home,8), *buildings=read_pointer(home,0);
    int n=visible_vector(units);
    void **actors=n?read_pointer(units,0):NULL;
    int taken[128],count=0;
    for(int i=0;i<rows->count;i++){
        GameObject *row=rows->items[i];
        if(!row || ((int32_t (COC_ABI *)(void *))vtable(row)[2])(row)!=2)return 0;
        int temporary=FIELD("remove");
        if(tick==3 ? !temporary : FIELD("tick")!=tick)continue;
        int x=FIELD("x"),y=FIELD("y"),type=FIELD("type"),hp=FIELD("hp");
        if(x<0 || y<0 || x>=25600 || y>=25600 || hp<0 ||
            (type!=76000005 && type!=76000020 && type!=76000033 && type!=76000035)) return 0;
        void *post=district_object(buildings,FIELD("id"));
        if(!post){if(temporary)return 0;continue;}
        if(temporary){
            void *data=read_pointer(post,0x18);
            if(!data || read_integer(data,0x18)<63000062 || read_integer(data,0x18)>63000080)return 0;
            if(tick==3){
                // Position the source before spawning, so the movement controller
                // starts here too. Writing actor coordinates after spawn snaps back.
                *(int32_t*)((char*)post+0x20)=x;
                *(int32_t*)((char*)post+0x24)=y;
                continue;
            }
        }
        void *unit=NULL;
        for(int j=0;j<n;j++){
            void *a=actors[j];
            if(!a || read_integer(a,0x20)!=x || read_integer(a,0x24)!=y)continue;
            void *data=read_pointer(a,0x18), *h=read_pointer(a,0x48);
            if(!data || read_integer(data,0x18)!=type || !h || read_integer(h,0x14)!=1)continue;
            int used=0;
            for(int k=0;k<count;k++)if(taken[k]==j)used=1;
            if(!used){unit=a;if(tick==4){taken[count++]=j;break;}}
        }
        if(!unit)return 0;
        void *health=read_pointer(unit,0x48);
        if(hp>read_integer(health,0x1c))return 0;
        *(int32_t*)((char*)health+0x20)=hp;
        if(temporary){
            void *h=read_pointer(post,0x48);
            if(!h)return 0;
            *(int32_t*)((char*)h+0x20)=0;
        }
    }
    return 1;
}
#undef FIELD
