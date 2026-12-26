# Bambu Studio 3MF 내부 구조와 CLI

공식 문서에는 3MF 안의 설정 파일 형식이 없다. 기준은 BambuStudio 소스(`src/libslic3r/Format/bbs_3mf.cpp`,
`PresetBundle.cpp`, `PrintConfig.cpp`)와 Mac Bambu Studio 2.08.03·2.09.02 CLI 실험이다.

## Zip 구성

| 경로 | 내용 |
|---|---|
| `3D/3dmodel.model` | build item(개체마다 4×3 transform) + component(부품마다 `p:path` 와 transform). 3MF Production Extension |
| `3D/Objects/object_N.model` | 부품 mesh. 꼭짓점은 부품 중심 기준 좌표 |
| `Metadata/project_settings.config` | JSON. printer·process·filament 를 합친 전체 설정(약 580 key) |
| `Metadata/model_settings.config` | XML. 개체·부품 이름, 개체별 설정, 부품 `mesh_stat`, plate 목록 |
| `Metadata/slice_info.config` | slice 결과(plate 별 `prediction` 초·`weight` g·filament `used_m`/`used_g`). export 만 하면 비어 있다 |
| `Metadata/plate_N.gcode` | slice 한 G-code. `; OBJECT_ID:` 와 `; stop printing object` 의 번호가 `model_settings` 의 `identify_id` 이고, `; FEATURE:` 가 Support·Support interface·Brim·Prime tower 를 가른다 |
| `Metadata/filament_sequence.json` | plate 별 filament 순서 |
| `Metadata/plate_N.png` 등 | 썸네일. CLI export 는 안 만들고 GUI 가 열 때 다시 그린다 |

## project_settings.config 의 핵심 key

| key | 값 |
|---|---|
| `print_settings_id` / `printer_settings_id` / `filament_settings_id` | preset 이름. GUI 는 이 이름으로 system preset 을 찾는다 |
| `inherits_group` | `[process 의 부모, filament 마다 "", printer 의 부모]` |
| `different_settings_to_system` | 같은 자리 구성의 목록. 각 칸은 바꾼 key 를 `;` 로 이은 문자열. **GUI 는 부모가 있는 preset 에서 이 목록에 없는 key 를 system 값으로 되돌린다** — 바꾼 key 는 반드시 적는다 |
| `curr_bed_type` | `Textured PEI Plate`·`High Temp Plate`·`Engineering Plate`·`Supertack Plate`·`Cool Plate`. 기본값이 Cool Plate 라 P2S 에서는 반드시 지정 |
| `filament_colour` | filament 수만큼 |
| `flush_volumes_matrix` / `flush_volumes_vector` / `filament_map` | CLI 가 4 slot 크기로 남긴다. filament 수에 맞게 자르지 않으면 slice 가 안 된다 |
| `wipe_tower_x` / `wipe_tower_y` | plate 마다 prime tower 모서리. 배치를 arranger 에 맡긴 plate 는 CLI 가 정하고, 고정 배치 plate 는 기본값(165, 250)이 bed 밖이라 지정해야 한다 |

값의 자료형: 대부분 문자열, filament·hotend 별 값은 문자열 list. process override 를 쓸 때 원래 list 인 key 는 list 로 둔다.

## model_settings.config

```xml
<object id="2">
  <metadata key="name" value="bracket"/>        <!-- GUI 에 보이는 이름 -->
  <metadata key="extruder" value="1"/>           <!-- filament 번호 -->
  <metadata key="wall_loops" value="2"/>         <!-- 이 개체만의 설정 -->
  <part id="1" subtype="normal_part" uuid="…">
    <metadata key="name" value="bracket"/>
    <metadata key="source_file" value="p1_1.stl"/>
    <mesh_stat face_count="802" edges_fixed="0" degenerate_facets="0" facets_removed="0" facets_reversed="0" backwards_edges="0"/>
  </part>
</object>
<plate>
  <metadata key="plater_id" value="1"/>
  <metadata key="plater_name" value="parts"/>
  …
</plate>
```

- 개체(object)·부품(part) 설정으로 쓸 수 있는 key 는 `PrintObjectConfig`·`PrintRegionConfig` 소속뿐이다(약 215개,
  `templates/bambu3mf.py` 의 `OBJECT_KEYS`). `initial_layer_speed`·`print_sequence`·`enable_prime_tower`·`curr_bed_type`
  같은 전역 key 를 개체에 적으면 GUI·slicer 가 조용히 무시한다.
- 부품(part) 단위 metadata 는 region key 만 먹는다. 여러 부품으로 된 개체는 개체 단위에 적는다.
- 여러 부품으로 된 개체의 filament 는 부품 단위 `extruder` 에서 읽는다. 개체 단위 `extruder` 는 없거나 첫 부품과 다를 수 있다.
- 부품 mesh 의 좌표에 `source_offset_x/y/z` 를 더하면 불러온 원본 파일의 좌표가 된다.
- G-code 의 좌표는 plate 하나의 bed 기준이고, `3D/3dmodel.model` 의 build item 은 plate 를 bed 크기의 1.2 배 간격으로 늘어놓은 좌표다.
- `mesh_stat` 의 `face_count` 가 넣은 삼각형 수와 다르거나 repair 칸이 0 이 아니면 studio 가 mesh 를 고친 것이다.

## CLI

```
BambuStudio --load-settings "machine.json;process.json" --load-filaments "f1.json;f2.json" \
            --load-assemble-list assemble.json --allow-multicolor-oneplate --allow-rotations \
            --export-3mf raw.3mf --outputdir <dir>
BambuStudio --slice 0 --export-3mf sliced.3mf --outputdir <dir> project.3mf     # 프로젝트 그대로 slice
```

- Mac: `/Applications/BambuStudio.app/Contents/MacOS/BambuStudio`, profile `…/Contents/Resources/profiles/BBL`.
- Linux: AppImage 를 `--appimage-extract` 로 풀어 `AppRun` 과 `resources/profiles/BBL` 을 쓴다. AppImage 가 `LC_ALL=C`
  라 한글 경로가 깨지니 `LC_ALL=C.UTF-8` 로 실행한다.
- `--load-assemble-list` 형식:

```json
{"plates": [{"plate_name": "parts", "need_arrange": true, "plate_params": {},
             "objects": [{"path": "/abs/p1_1.stl", "count": 1, "filaments": [1], "assemble_index": [0],
                          "pos_x": [0.0], "pos_y": [0.0], "pos_z": [0.0],
                          "print_params": {"wall_loops": "2"}, "height_ranges": []}]}]}
```

- `plate_name` 은 필수다.
- `need_arrange` 는 plate 단위 값이다. false 면 `pos_x/pos_y` 가 **STL 좌표 원점**이 놓일 bed 좌표가 된다.
- `assemble_index` 가 같은(1 이상) 항목끼리 한 개체의 부품이 되고, 부품끼리의 상대 위치는 유지된다. 0 이면 합치지 않는다.
  번호는 plate 안에서만 묶인다. 다른 plate 의 같은 번호는 별개의 개체가 된다.
- `print_params` 에 모르는 key 를 넣으면 CLI 가 버린다. 전역 key 는 버리지 않고 개체에 남긴다.
- 개체 이름은 `<파일 stem>_1` 로 붙는다.
- `--arrange`·`--load-filament-ids` 경로(STL 을 인자로 나열)도 있지만 plate 를 지정할 수 없어서 arranger 가 남은 부품을
  새 plate 로 넘긴다. plate 를 정해야 하면 assemble list 를 쓴다.

## Profile 평탄화

CLI 는 `--load-settings` 로 받은 JSON 에 적힌 key 만 읽고 나머지는 자체 기본값으로 채운다. system profile JSON 을 그대로
넘기거나 `inherits` 만 적은 user preset 을 넘기면 project_settings 에 기본값이 들어간다. 2026-10-12 측정 결과는 다음과 같다.

| export 방식 | start G-code | 가속 / 외벽 속도 | filament density | 같은 판 slice |
|---|---|---|---|---|
| `inherits` 만 적은 user preset | 46자 | 500 / 60 | 0 | 34분 40초, 0 g |
| 평탄화한 profile | 11,543자 | 10000 / 200 | 1.26 | 20분, 9.18 g |

평탄화 규칙(Bambu `PresetBundle` 과 같은 순서)은 `inherits` 부모 → `include` template(`name`·`type`·`from`·`instantiation`
제외) → 자기 key 다. P2S machine 은 start·end·layer change·filament change G-code 를 `include` template 으로 가져온다.

hotend 변형: P2S profile 은 hotend 종류(Direct Drive Standard / High Flow / E3D High Flow)마다 값을 하나씩 가진 list 를
쓴다(`*_extruder_variant` 가 목록, 첫 값이 Standard). 평탄화한 그대로 넘겨도 단일·다색 plate 모두 slice 되고, GUI 는 프린터의
`nozzle_volume_type` 으로 값을 고른다. 표의 값을 읽을 때는 각 list 의 첫 값이 표준 hotend 값이다.

## nozzle 이 둘인 기종 (H2D·H2D Pro·X2D)

- nozzle 번호는 1 이 왼쪽, 2 가 오른쪽이다. machine profile 의 `extruder_printable_area` 에서 1번은 bed 왼쪽 끝까지, 2번은
  오른쪽 끝까지 닿고, H2D 의 TPU 전용 변형(`Direct Drive TPU High Flow`)은 2번에만 있다. slice 결과 `slice_info.config` 의
  filament `group_id` 는 0 이 1번, 1 이 2번 nozzle 이다.
- `extruder_nozzle_stats`: nozzle 마다 `"<종류>#<개수>"`(예 `["Standard#1", "Standard#1"]`). GUI 는 프린터에서 채우고 CLI 는
  비워 두는데, 비어 있으면 slice 가 "No valid nozzle found. Please check nozzle count." 로 멈춘다.
- `flush_volumes_matrix` 는 nozzle 마다 filament 수 × filament 수 표 하나씩, 이어 붙인 길이다. filament 하나짜리 판에서 표가
  하나뿐이면 slicer 가 표 밖을 읽다가 비정상 종료한다(exit -11). `flush_multiplier` 도 nozzle 마다 하나.
- 배정은 `filament_map_mode` `"Manual"`, `filament_map`(filament 마다 1·2), `filament_nozzle_map`(0·1), `filament_volume_map`
  (nozzle 종류, Standard 0)으로 하고, plate 마다 `model_settings` 의 `filament_map_mode`·`filament_maps`·`filament_volume_maps`
  (공백 구분)도 같이 쓴다. plate 값이 있으면 project 값보다 우선한다.
- `inherits` 만 적은 preset 으로 export 하면 slice 는 되지만 CLI 가 H2D 를 불러오지 못하고 nozzle 1개짜리 일반 기본값
  (start G-code `G28` 한 줄)으로 만든다.

## nozzle 을 갈아 끼우는 기종 (H2C·H3C·P3C)

- machine profile 의 `extruder_max_nozzle_count` 는 extruder 하나에 들어가는 nozzle 수를 extruder 순서대로 적은 목록이다. H2C 는
  `["1", "6"]`, H3C 는 `["9"]`, P3C 는 `["7"]` 이다. nozzle 번호는 extruder 순서로 0부터 매긴다. H2C 는 0번이 왼쪽 extruder 의
  nozzle 이고 1–6번이 오른쪽 extruder 의 nozzle 이다.
- H3C 의 0.4·0.6·0.8 profile 은 nozzle 아홉 개 중 여덟 번째가 2.85 mm TPU 용 `TPU285` 다. `extruder_nozzle_stats` 에
  `Standard#8|TPU285#1` 로 적으면 CLI 는 `Standard#8` 만 남기고 그 여덟 개에 0–7번을 매긴다. TPU285 nozzle 에만 쓸 수 있는 filament 도 CLI 는 Standard
  nozzle 로 slice 하기 때문에, 그런 filament 가 있으면 `bambu3mf` 가 build 를 멈춘다.
- `filament_map_mode` 가 `"Nozzle Manual"` 이면 `filament_nozzle_map` 의 번호대로 slice 한다. plate 의
  `filament_map_mode` 에도 `"Nozzle Manual"` 을 적어야 한다. 적지 않으면 `Auto For Flush` 로 돌아간다.
- `filament_nozzle_map` 의 번호가 `filament_map` 의 extruder 와 어긋나면 "Nozzle assignment error" 로 멈춘다. H2D·H2D Pro 에
  `"Nozzle Manual"` 을 쓰면 "Nozzle Manual mode not supported" 로 멈춘다.
- 같은 extruder 안에서는 번호가 어느 filament 끼리 nozzle 을 같이 쓰는지만 정한다. H3C 에서 6·7번과 7·8번(`Standard#9`)으로 slice 한 G-code 는 설정
  주석을 빼면 같다.
- H2C 에 `"Manual"` 을 쓰면 extruder 만 정해지고 오른쪽의 어느 nozzle 을 쓸지는 studio 가 고른다.
- 배정 결과는 `slice_info.config` 에서 읽는다. `<nozzle>` 의 `id` 가 쓴 nozzle 의 번호이고, 각 `<filament>` 의 `group_id` 가 같은
  번호를 가리킨다.
- 두 filament 를 서로 다른 nozzle 에 배정하면 purge 가 줄어든다. H3C 0.4 로 2색 타일을 slice 하면 같은 nozzle 을 쓸 때
  4.47 g 이고, nozzle 을 나눠 쓰면 4.12 g 이다.

## 함정 모음

| 증상 | 원인 | 대응 |
|---|---|---|
| GUI 가 "support 없음, 벽 2" 같은 기본값을 보여 줌 | 바꾼 key 가 `different_settings_to_system` 에 없음 | 바꾼 process key 를 0번 칸에 적는다 |
| CLI slice 시간이 실제의 2.5배, 무게 0 g | 평탄화하지 않은 profile 로 export | 평탄화 |
| 이름으로 고른 preset 이 기종에 안 맞음 | `@BBL …` 꼬리가 기종과 다름, filament 파일이 `P1P/` 같은 하위 폴더에 있음, 파일 이름의 `/` 가 빈칸 | profile 의 `name` 으로 찾고 `compatible_printers` 로 거른다 |
| P2S 프로젝트가 Cool Plate | `curr_bed_type` 기본값 | 지정 |
| export 가 235 로 끝나고 `arrange failed: ap.name p<plate>_<부품>_…` 이 남음 | assemble list 의 plate 에 부품이 다 들어가지 않음 | 부품을 다른 plate 로 옮기거나 `plan()` 의 `fill` 을 낮춘다 |
| 부품이 plate 를 넘쳐 새 plate 로 감 | CLI 기본 bed 200 mm(평탄화하지 않은 machine) 또는 arranger 의 남은 부품 처리 | 평탄화한 machine 은 256×256 이 들어간다. plate 별 배치는 assemble list |
| filament 2개 plate 가 "gcode unprintable error_code 4" | 고정 배치 plate 의 prime tower 가 bed 밖(기본 165, 250) | `wipe_tower_x/y` 지정(`Plate.tower`) |
| `Invalid T command (T65535)` 로그 | P2S end G-code 의 `T65535`(정상) | 무시. 실패 원인은 다른 줄 |
| H2D·X2D 가 "No valid nozzle found" 또는 exit -11 | `extruder_nozzle_stats` 비어 있음, purge 표가 nozzle 수만큼 없음 | 위 절대로 채운다(`bambu3mf` 가 함) |
| mesh 삼각형 수가 다름 | studio 가 면적 0 삼각형(float32 에서 꼭짓점 둘이 같은 것)을 버림, 또는 repair | 미리 버리고, repair 가 있으면 빌드를 멈춘다(의도한 공동이 메워진다) |
| 부품이 공중에 떠서 slice | studio 는 개체를 놓인 높이 그대로 slice | 바닥을 z=0 으로 |
| 개체별 설정이 안 먹음 | 여러 부품 개체의 부품 단위에만 적힘, 또는 전역 key | 개체 단위에 적고 `OBJECT_KEYS` 로 검사 |
| 방금 쓴 3MF 를 읽다 깨짐 | studio 가 아직 쓰는 중 | zip 전체를 메모리로 읽은 뒤 쓴다 |
| 생성 스크립트로 다시 만들자 손으로 고친 설정이 사라짐 | 결과 3MF 만 수정 | 설정은 스크립트에 둔다 |
