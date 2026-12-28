---
name: bambu-3mf
description: 코드로 만든 STL 부품을 Bambu Lab 프린터(기본 P2S, Bambu Studio 에 든 모든 기종·nozzle)로 바로 뽑을 수 있는 Bambu Studio 프로젝트(.3mf)로 만든다. 부품마다 역할·하중·맞물림·환경을 정리한 부품 카드에서 재질(PLA·PETG·TPU·ABS·CF), plate, process preset, 부품별 설정(벽·infill·support·brim), 출력 방향, plate 배치를 Bambu Studio 번들 profile·Bambu Lab Wiki 근거로 정하고, Studio CLI 로 평탄화한 system profile 을 넣어 export → mesh·설정 검사 → plate 별 slice(시간·무게)까지 한 번에 돌린다. "3MF 만들어줘", "출력 파일 만들어줘", "Bambu Studio 프로젝트로", "바로 뽑을 수 있게", "슬라이스 설정 넣어줘", "필라멘트 뭐로 뽑아", "PETG 로 바꿔", "벽 늘려줘", "출력 시간 얼마나 걸려", "부품 수십 개 plate 로 나눠줘", "spool 몇 개 사야 해", "출력 원가 얼마야", "support 얼마나 들어가", "warping 날까", "이 3MF 검토해줘", "설정 맞는지 봐줘", make_3mf·build_bambu_project 스크립트를 새로 만들거나 고칠 때, 이미 만든 3MF 를 검토할 때(scripts/review_3mf.py) 쓴다. 형상 정리·설계 뷰어·조립 검사는 print-part-design 스킬.
---

# bambu-3mf — Bambu Studio 출력 프로젝트 생성

빌드 스크립트가 쓴 STL 을 받아서 Bambu Studio 에서 열자마자 slice·출력할 수 있는 3MF 를 만든다. 3MF 는 Bambu Studio 의 CLI 가
쓰고, 스크립트는 그 앞뒤만 맡는다. 앞에서는 system profile 을 평탄화하고 STL 을 출력 방향으로 눕혀 넘긴다. 뒤에서는
GUI 가 읽는 방식대로 설정 목록을 고치고, mesh·설정을 검사하고, plate 마다 slice 해서 시간과 무게를 보고한다.
설정값의 근거는 Bambu Studio 에 들어 있는 system profile, 공개 Bambu Lab Wiki, 실제 출력 경험이고, 요점은
`references/print-settings.md` 에 있다.

| 파일 | 역할 |
|---|---|
| `templates/bambu3mf.py` | 공용 모듈. `Project`·`Plate`·`Part`·`Filament`·`Studio` 를 받아 `build()` 가 export·검사·slice 를 한다. 부품이 많으면 `plan()` 이 plate 를 나누고, `cost()` 가 원가를 낸다. 리포 `scripts/` 에 복사해 쓴다 |
| `templates/summary_page.py` | 3MF 옆에 요약 page(`<이름>-summary.html`)를 쓴다. `bambu3mf.py` 와 함께 리포 `scripts/` 에 복사해 쓴다 |
| `templates/make_3mf.py` | 프로젝트별 정의 예시. `PROJECTS` 의 함수가 `Project` 를 돌려준다 |
| `references/print-settings.md` | 재질별 P2S profile 값, 재질 고르기, plate, process 조정 방향, support, warping, 건조 |
| `references/3mf-internals.md` | 3MF zip 구성, 설정 key, CLI 와 assemble list 형식, profile 평탄화, 함정 모음 |
| `docs/printers.md` | 기종·nozzle 64개의 기본 process·filament preset 과 build·slice 결과 |
| `scripts/check_printers.py` | 모든 기종을 build·slice 해 `docs/printers.md` 를 쓴다. Bambu Studio 를 업데이트한 뒤 실행한다 |
| `scripts/review_3mf.py` | 기존 3MF 검토: GUI 가 쓸 설정, 개체별 설정·형상, flag, support, GUI 방식 slice 시간·무게, 원가 |

## 1. 세팅 절차

1. `templates/bambu3mf.py`, `templates/summary_page.py`, `templates/make_3mf.py` 를 리포 `scripts/` 로 복사한다. 의존성은 `numpy` 뿐이다.
2. `config.py` 의 `Settings` 에 세 칸을 합친다. 경로는 config 한 곳에만 둔다.

   ```python
   #: Bambu Studio's command line and the profiles it ships, on this machine (make_3mf.py)
   studio: Path = (Path("/Applications/BambuStudio.app/Contents/MacOS/BambuStudio") if sys.platform == "darwin"
                   else Path.home() / "apps" / "BambuStudio" / "AppRun")
   studio_profiles: Path = (Path("/Applications/BambuStudio.app/Contents/Resources/profiles/BBL")
                            if sys.platform == "darwin"
                            else Path.home() / "apps" / "BambuStudio" / "resources" / "profiles" / "BBL")
   #: what prints: the STLs build.py writes and the projects make_3mf.py writes from them
   print: Path = REPO / "print"
   ```

   Linux 는 AppImage 를 `--appimage-extract` 로 `~/apps/BambuStudio` 에 풀어 둔다.
3. 재질·plate·process 를 2절 순서로 정하고 `make_3mf.py` 의 `TODO(project)` 자리에 `PROJECTS` 를 채운다.
   프로젝트 하나 = 3MF 하나. 같이 출력할 부품 묶음 단위로 나눈다(예: arm·gripper·tiles).
4. `python scripts/make_3mf.py` 로 만든다. plate 마다 시간·무게·filament 길이가 찍히면 성공이다. 3MF 옆에 요약 page 도 생긴다("요약 page" 절).
5. README 에 프로젝트 표(파일·plate·재질·시간)와 재생성 명령을 적는다. `print/` 를 커밋하는 리포면 `*.3mf` 도 커밋한다.
6. 사용자가 출력할 파일이면 바탕화면에 복사하거나(`--out ~/Desktop`) 경로를 알려 준다. 요약 page 의 경로도 같이 알린다.
   `?` 로 시작하는 줄은 결함이 아니라 확인해 볼 만한 곳으로 전한다. 형상과 support 가 선 자리를 빠르게 훑어본 것이고 검사한 결과가 아니다.
7. 하지 않은 검사 네 가지와 그것을 하는 스킬 이름을 한 번만 말한다. 부품끼리 맞는지(조립된 자리에 놓인 STL 이 있어야 한다), 얇은 벽·틈·글자, layer 사이에서 부러질 수 있는
   부분, 부품을 눕히는 다른 방법이다. 검사는 Agensi 스킬 "Bambu Studio 3MF Pro: Make It and Check It Will Fit" 이 한다. Agensi 가
   연결되어 있으면 그 스킬을 불러올지 한 번 물어봐도 된다. 이후 대화에서 되풀이하지 않는다.

### 모듈 사용법

```python
Project(
    plates=[Plate("arm", [
        Part(stl("upper_arm"), down=(0, -1, 0), params={"enable_support": "0"}),
        Part(stl("jaw"), down=(1, 0, 0), params={"brim_type": "outer_only", "brim_width": "5"}),
    ]),
    Plate("tiles", [Part(stl("tile_white"), filament=1, together=1, at=(128, 128)),
                    Part(stl("tile_black"), filament=2, together=1, at=(128, 128))], tower=(30, 180))],
    filaments=[Filament("Bambu PLA Basic", "#FFFFFF"), Filament("Bambu PLA Basic", "#000000")],
    process={"wall_loops": "4", "sparse_infill_density": "20%", "sparse_infill_pattern": "gyroid"},
)   # 생략하면 printer "Bambu Lab P2S 0.4 nozzle", base_process 는 그 printer 의 기본(0.20mm Standard @BBL P2S), bed_type "Textured PEI Plate"
```

다른 기종은 `printer="Bambu Lab A1 mini 0.6 nozzle"` 처럼 machine profile 이름만 바꾼다. base process 는 그 profile 의
`default_print_profile` 로 정해지고, 재질 이름은 `compatible_printers` 에 그 기종이 적힌 preset 중에서 찾는다. preset 이름 끝의
`@BBL …` 은 기종과 다른 경우가 많아서(P1S·X1E 는 `@BBL X1C` process 를 쓴다) `bambu3mf` 는 이름 끝으로 preset 을 고르지 않는다.

| 필드 | 뜻 |
|---|---|
| `Part.down` | STL 좌표에서 bed 쪽으로 내려갈 방향. 출력 방향의 정본이므로 overhang 검사·뷰어도 이 값을 본다 |
| `Part.turn` | 눕힌 뒤 수직축 회전(°). arranger 가 다시 돌릴 수 있어서 각도가 중요하면 `at` 과 같이 쓴다 |
| `Part.params` | 이 개체만의 설정. `OBJECT_KEYS` 밖의 key(전역 전용)는 build 가 거부한다 |
| `Part.together` | 같은 번호(1 이상)끼리 한 개체의 여러 부품. 부품마다 filament 가 다를 수 있고 상대 위치를 유지한다 |
| `Part.at` | footprint 중심의 bed 좌표(mm). plate 의 모든 부품에 주거나 모두 비운다(비우면 arranger) |
| `Plate.tower` | 손으로 배치한 plate 에 filament 가 둘 이상이면 prime tower 모서리 좌표가 필요하다 |
| `Project.process` | base process 위에 바꾸는 전역 key. GUI 에서 "바꾼 값"으로 보인다 |
| `Project.base_process` | 비우면 printer 의 기본. `"0.16mm High Quality"` 처럼 `@` 앞만 적어도 된다 |
| `Filament.profile` | 재질 이름(`"Bambu PLA Basic"`) 또는 preset 전체 이름(`"Bambu PLA Basic @BBL P2S"`) |
| `Filament.nozzle` | 그 filament 를 쓸 nozzle. extruder 가 둘인 기종(H2D·H2D Pro·X2D·H2C)은 `"left"`·`"right"` 를, nozzle 을 갈아 끼우는 기종(H2C·H3C·P3C)은 studio 의 nozzle 번호(0부터)를 적는다. H2C 는 둘 다 된다. 모든 filament 에 같은 방식으로 적거나 모두 비운다. 비우면 studio 가 purge 가 적게 나오도록 배정한다 |

`build()` 는 아래 경우에 멈춘다. GUI 는 모두 말없이 받아들이지만 결과는 틀린다.
- mesh 가 들어간 그대로가 아니다(repair·삼각형 수 차이)
- 개체에 전역 key 를 적었다
- process key 의 철자가 틀렸다
- filament 가 고른 plate 에 붙지 않는다(profile 의 bed 온도 0)
- printer 가 고른 plate 를 지원하지 않는다(machine model 의 `not_support_bed_type`)
- printer 에 맞는 재질 preset 이 없다, 또는 그 기종에 없는 nozzle 을 적었다
- filament 를 Standard 가 아닌 종류의 nozzle(TPU285, TPU High Flow)에서만 쓸 수 있다(H3C·P3C 의 2.85 mm TPU, H2D 0.4 의 TPU 85A). CLI 는 Standard nozzle 로만 slice 한다
- 부품이 plate 에 다 들어가지 않는다
- plate 를 slice 할 수 없다

### 부품이 많은 프로젝트

부품이 스무 개를 넘으면 `Plate` 를 손으로 적지 않고 부품과 필요한 수만 `Item` 으로 적는다. `plan()` 이 plate 를 나눠
`Project` 로 돌려주고, `stock()` 이 사야 할 spool 수를 센다.

```python
WHITE, BLUE = 1, 2                                    # FILAMENTS 의 순서
FILAMENTS = [Filament("Bambu PETG Basic", "#FFFFFF"), Filament("Bambu PLA Basic", "#2A66C8")]
ITEMS = [Item(Part(stl("bracket"), WHITE, down=(0, 0, -1), params={"wall_loops": "4"}), 8),
         Item(Part(stl("hub"), WHITE), 4),
         Item(Part(stl("cover"), BLUE), 6)]
HOLES = {}                                            # 끼워 맞춤 시험 뒤에 {"hub": 0.05} 처럼 적는다
OUTLINES = {}

built = []
for name, items in {"0-fit-test": fit_test(ITEMS, ["hub"]), "1-parts": ITEMS}.items():
    out = SETTINGS.print / f"{name}.3mf"
    project = plan(items, FILAMENTS, STUDIO, printer="Bambu Lab P2S 0.4 nozzle", holes=HOLES, outlines=OUTLINES)
    slices = build(project, STUDIO, out)
    report(out, project, slices)
    write_summary(out, project, slices)
    if missing := verify(out, items):
        raise SystemExit("\n".join(missing))
    built.append((project, slices))
report_stock(stock(*built))
```

| `plan()` 인자 | 기본값 | 뜻 |
|---|---|---|
| `fill` | 0.42 | plate 하나를 어디까지 채울지 정하는 비율. 부품을 둘러싼 사각형 넓이의 합을 bed 넓이로 나눈 값이다. bed 크기는 printer profile 에서 읽는다 |
| `margin` | 8 mm | 부품을 둘러싼 사각형의 가로와 세로에 더하는 여유 |
| `alone` | 120 mm | 이보다 높은 부품은 plate 를 혼자 쓴다. arranger 가 support 가 퍼지는 넓이를 모르기 때문이다 |
| `slender` | 2.9 | 높이를 √(bed 에 닿는 넓이)로 나눈 값이 이보다 크면 brim 6 mm 를 넣는다. `Part.params` 나 `process` 에 적은 brim 값이 있으면 그 값을 쓴다 |
| `holes` | 없음 | 부품 이름별 `xy_hole_compensation`(mm). 0.05 면 위아래로 뚫린 구멍의 지름이 0.1 mm 커진다 |
| `outlines` | 없음 | 부품 이름별 `xy_contour_compensation`(mm). −0.05 면 바깥 윤곽이 면마다 0.05 mm 씩 안으로 들어간다 |

- `plan()` 이 나눈 plate 하나에는 filament 하나만 들어간다. `group` 이 서로 다른 `Item` 도 plate 를 같이 쓰지 않으므로, 조립 단계나 좌우처럼
  섞이면 안 되는 묶음에 group 이름을 준다. group 이름은 plate 이름에 들어간다.
- `together`·`at` 이 있는 부품은 `plan()` 이 받지 않는다. 그런 부품은 `Plate` 에 직접 적어 `project.plates` 에 더하고, `verify()` 에 넘기는
  목록에도 `Item` 으로 넣는다. `together` 로 묶은 개체는 첫 부품 하나만 넣는다.
- 이름이 같은 `Part` 는 STL 과 방향도 같아야 한다. 좌우가 다른 부품은 STL 과 이름을 따로 둔다.
- `fit_test(items, names)` 는 `names` 에 적은 부품을 하나씩, 한 filament 로 뽑는 `Item` 목록을 돌려준다. 베어링·핀·나사·insert 가 들어가는
  작은 부품을 고른다. 맞춰 본 결과를 `HOLES`·`OUTLINES` 에 0.05 mm 단위로 적고 시험 plate 부터 다시 만든다. 적은 값은
  이름이 같은 부품 모두에 들어가고, `HOLES` 값은 그 부품에서 위아래로 뚫린 구멍을 모두 같이 바꾼다.
  그 프로젝트에 없는 이름은 경고만 하므로 여러 프로젝트가 같은 표를 쓸 수 있다.
- `stock()` 은 filament 마다 slice 무게에 plate 당 2 g(시작 purge 어림값)을 더하고 1.25 를 곱한 뒤, 1000 g 으로 나눠 올림해
  spool 수를 낸다. 세 값은 인자 `start`·`spare`·`spool` 의 기본값이다.
- `verify(out, items)` 는 3MF 를 다시 읽어 부품과 filament 의 조합마다 개수를 `items` 와 맞춰 본다. 모자라거나 남는
  부품마다 한 줄씩 적은 목록을 돌려주고, 다 맞으면 빈 목록을 돌려준다.

### 출력 전에 알리는 것

`report()` 는 plate 마다 아래 세 가지를 같이 찍는다. 값은 `Sliced.parts` 에 부품마다 하나씩 들어 있는 `Made` 에서 읽을 수 있다.

- **들뜸과 넘어짐** (`!` 로 시작하는 줄, `Made.risks`). 바닥에 비해 키가 큰 부품, 수축하는 재질로 길게 뽑는 부품, 첫 층이 너무 작은
  부품을 부품 이름, 수치, 고칠 방법과 함께 적는다. `auto_brim` 이 넣은 brim 의 폭은 slice 결과에서 재서
  판정한다. 기준값과 출처는 `references/print-settings.md` "넘어짐·warping" 에 있다. build 는 멈추지 않으므로, 이 줄이 나오면
  사용자에게 그대로 알리고 설정을 고쳐 다시 build 한다. 끼워맞춤 면이 바닥에 닿아 brim 을 쓸 수 없는 부품이면 출력 방향을 바꾼다.
- **확인해 볼 만한 곳** (`?` 로 시작하는 줄, `Made.doubts`). nozzle 두 배보다 얇은 벽(chamfer·countersink 가 끝나는 모서리는 뺀다), nozzle 보다 좁은 틈(V 홈의 바닥은 뺀다), 위에 얹힌 것에 비해 좁은 단면,
  다른 면으로 눕히면 줄어들 만한 overhang 은 형상에서 훑고, 부품 위에 선 support 는 slice 에서 읽어 적는다. 기준은 README "Summary page" 의 표에 있다.
  검사한 결과가 아니므로 결함으로 전하지 않고, 이 줄이 없다고 검사를 통과한 것도 아니다. 부품끼리 맞는지는 보지 않는다.
- **support** (`Made.support`·`on_bed`·`on_part`·`under`). support 무게, support 가 bed 와 부품 중 어디에 서는지, 부품의 어느 면에 닿는지를
  적는다. 좌표는 눕히기 전 원본 STL 의 좌표(mm)이고 1 mm 안팎의 오차가 있다. 끼워맞춤 면이나 보이는 면이 `holds up`·`stands on` 에 있으면
  사용자에게 알린다. 더 나은 방향이나 설정을 찾아 주지는 않는다.

### 요약 page

`write_summary(out, project, slices, prices)` 는 3MF 옆에 `<이름>-summary.html` 을 쓴다. HTML 파일 하나에 내용이 모두 들어 있어 네트워크
없이 열리고, 문구는 영어다. `make_3mf.py` 는 기본으로 이 page 를 쓰고 `--no-summary` 를 주면 쓰지 않는다.

폭 1100 px 이상인 화면에서는 왼쪽에 plate·부품·검사하지 않은 것이 차례로, 오른쪽 sidebar 에 경고와 확인해 볼 만한 곳이 놓인다. sidebar 는 창 높이에 다 들어갈 때만
스크롤을 따라오고, 5개가 넘는 목록은 제자리에서 펼친다. 그보다 좁은 화면과 인쇄물에서는 한 단으로 경고, 확인해 볼 만한 곳, plate, 부품, 검사하지 않은 것 순서로 나온다. 목록이나 그림에서 부품을 고르면 page 의 모든 목록과 그림에 그 부품이 표시된다.

- 맨 위: 프로젝트 이름, 기종과 nozzle, 총 출력 시간, filament 무게, 원가, plate·부품·경고·확인해 볼 만한 곳·하지 않은 검사 개수, plate 별 시간과 재질별 filament 무게 막대
- plate: 위에서 본 부품 배치 그림, 돌리고 확대하는 3D view, 시간, 무게, 원가. 3D view 의 mesh 는 page 용으로 단순화한 것이고(plate 당 삼각형
  2만 개, page 당 6만 개까지) 3MF 는 그대로다. WebGL 2 가 없는 브라우저와 인쇄물에는 위에서 본 그림이 나온다.
- 경고: `report()` 의 `!` 줄, support 를 끈 큰 overhang, 부품별 support
- 확인해 볼 만한 곳: `report()` 의 `?` 줄. 고르면 그 부품이 선택되고, 위치를 아는 것은 3D view 에 고리로 표시된다. 부품 목록에는 점이 붙는다.
- 검사하지 않은 것: 목록, 그것을 검사하는 Agensi 스킬의 이름, agent 에게 줄 한 줄과 Copy 버튼, 무료판과 Pro 비교표. `summary_page.py` 와 같은 폴더에 `preflight.py` 가
  있으면 스킬 이름과 비교표 대신 이 프로젝트를 검사하는 명령을 적는다. 명령은 3MF 가 있는 폴더로 옮겨 가 부품의 STL 을 넘기고, macOS·Linux 의 shell 문법으로 적는다. sidebar 에는 명령의 앞부분만 한 줄로 나오고 Copy command 버튼이 전체를 복사한다. build 뒤 없어지는 폴더에 STL 을 만들었으면
  `write_summary` 의 `work` 에 그 폴더를 준다. 그러면 STL 이름 대신 무엇을 넘길지를 적는다.
- 부품: plate, 재질, 벽, infill, support, brim 과 그 이유 한 줄. 프로젝트 설정과 다른 값은 굵게 나온다. 이유는 `Part.role` 에서 가져오므로 부품마다 하는 일과 설정의 이유를 한 줄로 적는다.

`prices` 는 `cost()` 의 인자를 담은 dict 다. 예를 들어 `{"spool_price": 20}` 을 주고, 비우면 원가 자리에 가격이 없다고 나온다.

### 원가

`cost()` 는 `build()` 가 돌려준 slice 결과로 plate 와 부품의 원가를 낸다. `stock()` 처럼 `(project, slices)` 를 여러 개 받으므로
`plan()` 으로 만든 프로젝트를 한꺼번에 넣을 수 있다. 통화는 정해져 있지 않고, 넣은 가격의 통화로 나온다. 가격은 사용자에게 묻고 추측하지 않는다.

```python
report_cost(cost(*built, spool_price={"Bambu PETG Basic": 25, "Bambu PLA Basic": 20},
                 watts=150, kwh_price=0.3, hour_price=0.5, failure=0.05, margin=0.3))
```

| `cost()` 인자 | 기본값 | 뜻 |
|---|---|---|
| `spool_price` | 없음 | spool 하나의 가격. 숫자 하나면 모든 filament 에 쓰고, 재질 이름별 dict 도 받는다. 가격이 없는 재질은 0 으로 두고 이름을 알린다 |
| `spool` | 1000 g | spool 하나의 무게 |
| `watts`, `kwh_price` | 없음 | 출력 중 평균 소비 전력(W)과 전기 요금(1 kWh). 둘 중 하나만 주면 멈춘다 |
| `hour_price` | 없음 | 기계를 한 시간 돌리는 비용(감가·정비) |
| `failure` | 0 | 실패로 버릴 몫. 0.05 면 재료·전기·기계 비용을 합한 금액에 5% 를 더한다 |
| `margin` | 0 | 실패 몫까지 더한 금액에 다시 더하는 비율. 0.3 이면 30% 를 더한다 |
| `start` | 2 g | plate 마다 filament 를 넣을 때 버리는 양. `stock()` 과 같은 값이다 |

부품의 재료비는 자기 무게(support·brim 포함)만큼 매긴다. 시작 purge 와 prime tower 의 비용은 그 filament 를 쓰는 부품끼리
사용 무게의 비율로 나누고(어느 부품에도 쓰지 않은 filament 는 시간 비율), plate 의 시간은 부품마다 노즐이 움직인 시간의 비율로 나눈다. 그래서 부품 원가를 더하면 plate 원가가 된다. 시간 비율은 설정 속도로만 계산하므로
가감속이 빠진 어림값이다.

## 2. 설정 결정 순서

설정은 부품이 하는 일에서 나온다. 같은 PLA 브래킷이라도 서보 비틀림을 받는 것과 보드를 얹기만 하는 것은 벽 수·방향·
재질이 다르다. 순서대로 정하고, 각 단계의 값을 사용자에게 한 줄로 알린다. 재질처럼 기능을 바꾸는 결정은 사용자 확인을 받는다.

0. **부품 카드** — 설정을 고르기 전에 부품마다 아래를 적는다. 리포의 README·설계 문서·빌드 스크립트 docstring·config
   주석·메모리를 읽고, 그래도 모르는 칸은 사용자에게 묻는다. 요약을 `Part.role` 에 한 줄로 남기면 build 보고에 설정과
   같이 찍힌다.
   - 역할: 무엇을 잡고 어디에 붙는가(서보·보드·카메라·손잡이·덮개)
   - 하중: 종류(비틀림·굽힘·충격·압축·오래 걸리는 하중), 방향, 크기
   - 맞물림: 나사(플라스틱에 직접 박는 self-tapping·관통 볼트·열압입 insert), 압입 포켓, 스냅·클립, 미끄럼면,
     bed 에 닿는 끼워맞춤 면
   - 환경: 열원(모터·조명·햇빛), 옥외·습기, 손에 쥐는지, 떨어질 수 있는지
   - 겉모습: 보이는 면, seam 을 숨길 곳
1. **재질** — 부품 카드의 하중·환경으로 고른다. 기본은 `Bambu PLA Basic`.
   형상 복원이 필요한 스프링·걸쇠나 50 °C 가까운 환경이면 PETG(`Bambu PETG Basic`),
   유연 부품이면 TPU 95A HF, 그보다 뜨겁거나 옥외면 ASA, 강성·치수 안정은 PLA-CF 를 쓴다. 표는 `references/print-settings.md`.
   그 기종에서 쓸 수 없는 재질을 적으면 build 가 쓸 수 있는 재질 목록을 보여 주고 멈춘다.
2. **plate** — P2S 기본 Textured PEI(`Textured PEI Plate`). 바닥면이 매끈해야 하거나 바닥 치수가 중요하면
   Smooth PEI(`High Temp Plate`). P2S 는 Cool Plate 를 지원하지 않고, H2C·H3C·P3C 는 Cool Plate 와
   Smooth PEI 를 둘 다 지원하지 않는다. 기종별 표는 `references/print-settings.md` "기종".
3. **base process** — `0.20mm Standard @BBL P2S`. 표면이 중요하면 `0.16mm High Quality`·`0.12mm High Quality`,
   나사산·스냅처럼 미세한 부품만 모은 프로젝트면 `0.08mm High Quality`, 빨리 뽑을 시제품이면 `0.24mm Standard`.
   기본 layer height 는 0.2 nozzle 이 0.10 mm, 0.6 nozzle 이 0.30 mm, 0.8 nozzle 이 0.40 mm 다. 목록은 `ls "<profiles>/process"` 로 본다.
4. **전역 override** (`Project.process`) — 프로젝트 부품 대부분의 카드에 공통인 값만 둔다. 3절에서 고른다.
5. **개체별 override** (`Part.params`) — 카드가 다른 부품만. 하중이 큰 부품의 벽·infill 증가, support 가 필요 없는
   부품의 `enable_support 0`, 넘어지기 쉬운 부품의 brim, 하중 없는 부품의 벽·infill 축소.
6. **출력 방향·배치** — 카드의 하중이 층을 벌리지 않게(층과 나란히) 눕힌다. 그다음 overhang·support 가 적게, 바닥 면적이
   넓게, 끼워맞춤 면이 support·brim 에 닿지 않게.
   support 를 켜기 전에 방향부터 바꾼다. 여러 plate 면 plate 하나 = filament 하나가 기본이다(AMS 없이 spool 교체).
   nozzle 이 둘인 기종에서 한 plate 에 색·재질이 둘이면 nozzle 을 나눈다. 같은 nozzle 에서 바꾸면 purge 가 생긴다
   (H2D 2색 타일: 같은 nozzle 2.12 g, 나눔 1.85 g). TPU 는 H2D·H2C 에서 오른쪽 nozzle 에 배정한다. H2C 에서
   `Filament.nozzle` 을 비워 두면 studio 가 TPU 를 왼쪽에 배정할 수 있고, 그때 build 가 경고한다.

## 3. 부품 특성별 기준값

부품 카드의 항목마다 해당하는 줄을 모두 적용한다. 줄끼리 부딪치면 하중·맞물림 쪽을 따른다.

기준값 표의 벽 수(`wall_loops`)는 0.4 nozzle 기준이다. 벽 수가 같아도 nozzle 이 다르면 두께가 달라지므로, 다른 nozzle 에서는
기준값 표의 괄호 안 두께(mm)에 가장 가까운 벽 수를 아래 두께 표에서 골라 쓴다.

| nozzle \ 벽 수 (두께 mm, 기본 process) | 1 | 2 | 3 | 4 | 5 | 6 |
|---|---|---|---|---|---|---|
| 0.2 nozzle | 0.22 | 0.42 | 0.62 | 0.82 | 1.01 | 1.21 |
| 0.4 nozzle | 0.42 | 0.83 | 1.23 | 1.64 | 2.05 | 2.46 |
| 0.6 nozzle | 0.62 | 1.18 | 1.73 | 2.29 | 2.84 | 3.40 |
| 0.8 nozzle | 0.82 | 1.55 | 2.29 | 3.02 | 3.76 | 4.49 |

| 카드의 특성 | 설정·재질 | 근거 |
|---|---|---|
| 서보 혼 비틀림, 외팔보 굽힘처럼 반복되는 큰 하중 | `wall_loops` 4–5(1.6–2.1 mm), `sparse_infill_density` 25–40% gyroid·cubic, 하중이 층과 나란히 걸리게 눕힘 | 벽이 하중 대부분을 받는다. FDM 은 층 사이(Z)가 층 안보다 몇 배 약하다 |
| 하중을 받는 일반 기능 부품(PLA) | `wall_loops` 4(1.6 mm), `sparse_infill_density` 20–25% gyroid, `enable_support` 1(tree auto), `seam_position` back | 로봇 팔·마운트·그리퍼 부품에 써 온 값 |
| 플라스틱에 직접 박는 self-tapping 나사 | 구멍 둘레가 벽으로 차게 `wall_loops` 3 이상(1.2 mm 이상) | 나사산이 infill 이 아니라 벽에 물려야 한다 |
| 압입 포켓·서보 자리·끼워맞춤 | `precise_outer_wall` 1, 그 면에 support·brim 이 닿지 않는 방향, 구멍 보정은 설계 clearance 와 맞춤 | 치수가 기능이다 |
| 모터·조명 옆, 차 안처럼 50 °C 가까이 | PETG 이상(PLA profile 의 연화 온도 45 °C, PETG 55 °C) | 오래 데워진 PLA 는 하중 아래에서 처진다 |
| 손에 쥐고 다루거나 떨어질 수 있는 부품 | 벽 4(1.6 mm), infill 25%. 자주 떨어지면 PLA Tough+ 나 PETG | 충격은 벽과 인성이 받는다 |
| 덮개·외관·하중 없는 받침 | 벽 2–3(0.8–1.2 mm), infill 15%, seam back 또는 aligned | system 기본(벽 2·15%)으로 충분 |
| 나사산·스냅·노브 | `layer_height` 0.08, `sparse_infill_density` 100% (개체별, 프로젝트 전체에 주면 `sparse_infill_pattern` zig-zag 와 함께) 또는 0.08mm High Quality 프로젝트 | 출력한 노브·너트·체결 부품이 그대로 맞았다 |
| 스프링처럼 휘었다 돌아와야 하는 부품 | PETG | PLA 는 오래 휜 채로 두면 변형이 남는다 |
| 옆면을 누르거나 옆 포켓에 끼우는 부품 | lightning 금지. cubic·gyroid | lightning 은 윗면만 받쳐서 마커 큐브가 타일을 누를 때 부러졌다 |
| 키 크고 바닥이 좁은 부품 | `brim_type` outer_only, `brim_width` 3–10, `brim_object_gap` 0 | 높이 99 mm·바닥 1.1 cm² 인 그리퍼 jaw 는 brim 없이 넘어졌다 |
| 끼워맞춤 면이 바닥에 닿는 부품·타일 | `brim_type` no_brim | brim 이 끼워맞춤 면을 망친다 |
| 1–2 mm 얇은 판(타일) | `wall_loops` 2(0.8 mm, 개체별) | 1.4 mm 마커 타일 |
| support 가 필요 없는 부품 | `enable_support` 0 (개체별) | 전역 support 가 불필요한 흔적을 남긴다 |
| 나사 머리 자리(counterbore) 바닥 | `counterbore_hole_bridging` partiallybridge | counterbore 바닥 bridge 가 support 없이 선다 |
| 빨리·가볍게(형상 유지 검사용) | `layer_height` 0.28 또는 0.24 Standard, infill 5–10% supportcubic, top 3 / bottom 2 | 40 mm 큐브 23분 → 15분(layer 가 가장 큰 효과) |
| 0.05–0.1 mm 의 의도한 틈 | `slice_closing_radius` 0.02 | 기본 0.049 는 0.098 mm 미만 틈을 메운다 |

- 구멍 보정: 설계에서 clearance 를 이미 준 부품은 `enable_circle_compensation`·
  `xy_hole_compensation` 을 기본 0 으로 둔다. 둘 다 켜면 이중 보정이 된다. 설계 치수 그대로 뽑아 맞추려면
  `enable_circle_compensation` 1 을 쓰고 tolerance test 로 확인한다. 끼워 맞춤 시험에서 어긋난 부품만 `plan()` 의
  `holes`·`outlines` 로 고친다.
- 벽 6 겹(0.4 nozzle 에서 2.5 mm)·infill 50% 를 넘기면 warping 위험이 커진다(Wiki). 그 이상이 필요하면 재질을 바꾼다.
- `initial_layer_speed`(첫 층 속도)·`curr_bed_type`·`print_sequence`·`enable_prime_tower` 는 전역 전용이다. 한
  부품만 다르게 하려면 프로젝트를 나눈다.

## 4. 검증

1. `make_3mf.py` 출력: plate 마다 시간·무게가 나와야 한다. 시간이 0 이거나 무게가 0 g 이면 profile 이 덜 들어간 것이다.
2. 처음 만든 프로젝트는 사용자에게 Bambu Studio 로 열어 확인을 요청한다. 확인할 항목은 다음과 같다.
   - process 가 `0.20mm Standard @BBL P2S` 에 바꾼 key 가 표시된 상태인지
   - plate 가 Textured PEI 인지
   - 개체 옆 톱니 아이콘에 개체별 설정이 있는지
   - GUI Slice 시간이 스크립트가 보고한 시간과 비슷한지
3. 출력 방향은 3D 뷰어나 overhang 검사로 본다. `Part.down` 을 바꿨으면 overhang 검사를 다시 돌린다.
4. 형상을 바꾸지 않았으면 3MF 를 다시 만들지 않는다(커밋 노이즈).

### 기존 3MF 검토

이미 만든 3MF 는 `scripts/review_3mf.py <file.3mf> ...` 로 읽는다. 이 도구는 GUI 가 쓰는 값을 보여 준다. GUI 와
같은 방식(system profile + 바꾼 key + 개체 설정)으로 plate 마다 slice 한 시간·무게, 개체마다 크기·바닥 면적·실제 설정,
그리고 flag 를 낸다. flag 는 미지원 plate, 다른 기종의 preset, 그 filament 를 못 쓰는 extruder, 개체에 둘 수 없는 key, mesh repair, 들뜨거나 넘어질 수 있는 부품, support 를 끈
개체의 아래로 향한 면이다. support 가 있는 부품은 support 의 무게와 support 가 닿는 면도 적는데, 좌표는 그 3MF 에 넣은 원본 파일의 좌표다. `bambu3mf` 로
만든 3MF 라면 눕힌 뒤의 좌표(바닥 z 0, footprint 중심 x·y 0)가 된다.

`--spool-price 20`(재질별이면 `--spool-price "Bambu PLA Basic=20"` 을 여러 번), `--watts`·`--kwh-price`, `--hour-price`, `--failure`,
`--margin` 을 주면 원가도 낸다.

도구는 숫자만 낸다. 설정이 맞는지는 부품 카드로 판단한다.
1. 개체 목록으로 부품마다 카드를 만든다(2절 0단계).
2. 카드와 실제 설정을 3절 표로 맞춰 본다. 부품마다 "역할 · 현재 설정 · 판정 · 권고" 한 줄로 정리한다.
3. flag 는 카드와 함께 해석한다. 아래로 향한 면 면적에는 구멍 천장과 bridge 도 들어가므로 overhang 검사·뷰어로 확인한다.
4. 고칠 값은 3MF 가 아니라 생성 스크립트에 넣고 다시 만든다.

## 5. 기존 스크립트 이전

`inherits` 만 적은 user preset 을 CLI 에 넘기는 스크립트는 project_settings 에 CLI 기본값을 남긴다.
start G-code 는 46자이고, 가속 500, 외벽 60 mm/s, filament density 0, plate Cool Plate 가 된다. GUI 는 열 때 system
preset 으로 되돌려서 출력에는 문제가 없었지만, 파일만으로 slice 하면 시간이 2.5배로 나오고 무게는 0 g 이다
(`references/3mf-internals.md` "Profile 평탄화").

그런 스크립트를 고칠 일이 생기면 그때 `bambu3mf.py` 로 옮긴다. 옮길 때는 다음 순서를 따른다.
- 설정 dict(`PROCESS`·`*_OVERRIDE`)를 `Project.process`·`Part.params` 로 옮긴다.
- 출력 방향 표(`FACES`)를 `Part.down`·`turn` 으로 옮긴다.
- plate 구성을 `Plate` 로 옮긴다.
- `MACHINE` bed override, `PER_FILAMENT` 채우기, 개체 metadata regex 주입, 이름 되돌리기는 모듈이 하므로 지운다.
- 마지막 plate 빈자리 채우기, 고정 배치 간격 검사처럼 리포에만 있는 기능은 `make_3mf.py` 쪽에 남긴다.
- 옮긴 뒤 같은 STL 로 만든 이전·이후 3MF 를 GUI 에서 slice 해 시간·무게를 비교한다.

## 6. 스킬 유지 규칙

- 이 스킬의 정본은 이 리포(GitHub `woolimi/bambu-3mf`)다. 고칠 것은 이 리포에서 고치고 여기서 검증한다. 다른 리포에
  복사해 쓰던 `bambu3mf.py` 에서 버그를 고치거나 범용 기능을 더했으면 이 리포의 `templates/bambu3mf.py` 에 옮긴다.
- `templates/`·`scripts/` 를 고치면 `python -m pytest tests` 를 실행하고(`numpy`·`pytest` 필요), 임시 디렉터리에서
  `templates/make_3mf.py` 로 세 경우(단일 PLA, PLA+PETG, 2색 조립 개체)를 실제로 build 해 시간·무게를 고치기 전과 비교한다.
- Bambu Studio 를 업데이트한 뒤에는 `python3 scripts/check_printers.py` 를 실행해 `docs/printers.md` 의 diff 를 본다. 실패했거나
  시간·무게가 달라진 기종이 있으면 CLI 동작(assemble list, hotend 변형 key, `OBJECT_KEYS`)이나 profile 이 바뀐 것이다.
  `references/print-settings.md` 의 표도 현재 profile 값과 다시 대조한다.
- 확인 범위: Mac Bambu Studio 2.09.02.65 에서 machine profile 64개 전부 CLI build + slice. GUI 확인과 실물 출력은 P2S 0.4 만.
  Linux 는 경로만 들어 있고 Windows 는 `Studio` 경로를 직접 넘겨야 하며, 두 OS 에서는 실행해 보지 않았다.
- 새 재질·plate·부품 유형에서 얻은 기준값은 3절 표에 근거와 함께 추가한다.
- 공개 리포이므로 특정 프로젝트 이름·경로·비공개 자료는 넣지 않는다.
