# 배포 묶음 기록 v1.16-20261128-r4

참고: `v1.16-20261128-r2`와 `v1.16-20261128-r3`은 공개하지 않은 내부 판이며, 직전 공개판은 `v1.16-20261128`입니다.

내부 기록입니다. 사용자에게 보이는 변경 내역은 [RELEASE_NOTES_v1.16-20261128-r4.md](RELEASE_NOTES_v1.16-20261128-r4.md)에 있습니다.

## 1. ZIP 정체성

| 항목 | 값 |
| --- | --- |
| 파일 | `Beast-Saga-Korean-Patch-v1.16-20261128-r4.zip` |
| 크기 | 1,250,681,027 바이트 |
| SHA-256 | `5758a8d5a30004f7ac760b5adbf505960348c36b9d87a8a8161b72531361c3bd` |
| manifest | 1,009,788 바이트, SHA-256 `82ac0a21a8e56c32a40f610f32abb55c25ad4e7e8b9542e0650429600c501446` |
| ZIP 항목 수 | 1,161 (상위 폴더 1개 `Beast-Saga-Korean-Patch-v1.16-20261128-r4`) |
| 대상 파일 수 | 444 (`file_count`) |
| 대상 총 바이트 | 4,117,895,086 |
| 차분 총 바이트 | 1,249,857,674 (payload 1,151개, 미사용 0, 이름 형식 오류 0) |
| 버전 / 생성 시각 | `v1.16-20261128-r4` / `2026-12-24T23:15:47+09:00` |
| 게임 | 1.16 / 빌드 `26994564` |
| 바탕 묶음 | `base_package.zip_sha256` = `38e33022bad4831ab53d79f5691a51ad54767064fc8f7703d7d5d001f384831a` |

바탕 묶음 이름(`base_package.name`)은 이전 manifest의 `base_package`를 이어받아 `Beast Saga 한국어 패치 v0.98(임시)`로 적혀 있습니다.

실기 검증(2026-12-24 23:38 KST)에 쓴 ZIP은 1,250,680,976 바이트, SHA-256 `3268ce427a3a44c77932a39a4b6b674b6f0a68c527e9d75e0be138b7ebc48f4c`였습니다. 그 뒤 `읽어주세요.txt` 문구만 고쳐 다시 만든 이 ZIP은 1,250,681,027 바이트, SHA-256 `5758a8d5a30004f7ac760b5adbf505960348c36b9d87a8a8161b72531361c3bd`입니다. 차이는 `읽어주세요.txt` 항목 하나(압축 전 3,453→3,575바이트, 압축 1,749→1,800바이트, ZIP +51바이트)뿐이고 나머지 1,160개 항목의 압축 바이트와 manifest(1,009,788바이트, SHA-256 `82ac0a21a8e56c32a40f610f32abb55c25ad4e7e8b9542e0650429600c501446`)는 같습니다. 이전 ZIP은 `dist-r4/superseded-3268ce42/`에 보관합니다.

## 2. 직전 묶음과의 연결

- 이번 ZIP은 r3과 **같은 바탕 묶음**인 내부 빌드 `v1.16-20261128-r2`(ZIP SHA `38e33022…f384831a`, 1,250,670,229 바이트)을 입력으로 만든 것입니다. **r3은 공개한 적이 없으므로 차분 사슬에 넣지 않았습니다.** r4 manifest에는 r3 ZIP SHA `913a902c…`와 r3 목표 `resources.assets` `5d618921…83289a`가 들어 있지 않음(0건)을 확인했습니다.
- r4는 r3의 48행에 저장·불러오기 목록 표식 `n35_kqw9` 3행을 더한 51행을 r2 목표 자산(`494d095a…0f3ff3`)에 적용해 만들었습니다. r3도 공개하지 않은 내부 판 `v1.16-20261128-r2`를 입력으로 만들었습니다.
- **r3 대비 대상(target)이 달라진 파일은 `BeastSaga_Data/resources.assets` 하나입니다.** 나머지 443개 대상의 목표 해시·크기는 r3과 같습니다(대상 444개 전수 비교).

| 항목 | r2 목표 | r3 목표 | r4 목표 | r4 새 차분 |
| --- | --- | --- | --- | --- |
| `BeastSaga_Data/resources.assets` | `494d095a…0f3ff3` (5,432,296) | `5d618921…83289a` (5,432,872) | `e084745a…3eb1c38` (5,432,896) | `c5b7ee81…5ec74b3` 8,272 바이트 |
| `BeastSaga_Data/StreamingAssets/KFTypeTable.bytes` | `4754282e…457b53` (2,462) | `3d745c4e…5845ef64e` (2,462) | `3d745c4e…5845ef64e` (2,462) | `52f6259d…0eb9a7d8` 259 바이트 |

- `resources.assets` 차분 사슬: `0d8f2f11`(순정) → `478748b7`(공개판) → `494d095a`(내부 r2) → `e084745a`(이번). 입력 변형은 `0d8f2f11→[478748b7, 494d095a, e084745a]`, `478748b7→[494d095a, e084745a]`, `494d095a→[e084745a]`입니다.
- `KFTypeTable.bytes` 차분 사슬: `9a370f8d`(순정) → `4754282e` → `3d745c4e`. r4 목표는 r3과 같은 `3d745c4e`입니다. r4의 새 단계는 이전 목표 `4754282e`를 입력으로 다시 검증해 만들었으며, payload는 상대 경로 헤더로 다시 인코딩되어 r3의 payload(`f8a5aa52…`, 339 바이트)와 파일 이름·크기만 다릅니다(디코드 결과 해시 동일).
- `sharedassets0.assets` 목표는 `f292a9f4…1308`(r2·r3과 같음) 그대로입니다. `global-metadata.dat` 목표는 `a6d749b8…b7b0bf`(공개판·r2·r3과 같음)이며 이번 ZIP은 이 파일을 바꾸지 않습니다.
- r4 `resources.assets` 새 차분은 `494d095a`(r2 목표) → `e084745a` 8,272바이트이며, `resources.assets` 목표는 r3보다 24바이트 큽니다(패키지 문자열 1개 추가와 xml 두 표의 값 길이 변화).

## 3. 내부 구성

`.korean_patch_data/`: manifest 1,009,788, `install.ps1` 20,872, `xdelta3.exe` 336,896, `SaveActorMigrator.exe` 15,872, `actor_key_map.tsv` 31,164, `display_map.tsv` 75,414, `THIRD_PARTY_NOTICES.txt` 2,764, `xdelta3_README.md` 2,316, payload 1,151개. 상위 폴더에 `읽어주세요.txt`(3,575)와 `한국어패치_설치.cmd`(755).

## 4. 저장·불러오기 목록 `重` 요소(`n35_kqw9`) 조사와 수정

대상은 `resources.assets`의 `SaveData_fui`(pathID 215, 패키지 ID `utv61o0g`) `ListItem2`(item ID `ki7018`) 자식 9번 `n35_kqw9`(오브젝트 이름 `Chong`, 원문 `重`, 키 `utv61o0gki7018-n35_kqw9`)입니다.

| 조사 항목 | 확인 결과 |
| --- | --- |
| 형식 | 타입 6 = GTextField(글자 필드). 버튼이 아님. 같은 컴포넌트의 `n33_p9tj`는 타입 9 컴포넌트(버튼 확장)이고 이름이 `Delete`인 휴지통 버튼 |
| touchable | 자식 블록 0의 터치 플래그는 1(true)이지만 FairyGUI `GTextField`는 터치를 받지 않는 표시 객체로 문서화되어 있음. `visible` 플래그는 기본 0(숨김)이고 저장이 있는 칸에서만 런타임에 표시됨 |
| 컨트롤러·gear | 자식 블록 2의 gear 개수 0, 그룹 -1. 컴포넌트 `ListItem2`의 컨트롤러는 `Type`(페이지 0,1,2,4,3)·`Click`(0,1)·`Empty`(0,1)이고 `SaveDataPanel`은 `SurePanel`(0,1,4,5,6)·`Page`(0,1)이지만, 모두 action이 없고 이 요소에 걸린 gear가 없음 |
| 문자열 공유 | 패키지 문자열 인덱스 47(`덮기`)을 읽는 슬롯은 이 요소 하나뿐(shares=1). `languageCHT`·`languageEN` xml에 같은 키가 있고 `languageCH`에는 키가 없음 |
| global-metadata | `n35_kqw9`, `utv61o0gki7018`, `utv61o0g`, `SaveData_fui`, `ListItem2` 리터럴 0건. 독립 문자열 `Chong` 리터럴도 0건(긴 이름·다른 계열 `충` 관련 문자열에만 부분 일치). 코드가 이 요소를 이름으로 직접 다루는 흔적은 확인되지 않음 |
| 상태 표식 여부 | r3 실기 캡처(load.png, save.png)에서 수동·빠른·자동 등 저장이 있는 모든 칸에 노란 `덮기`가 보이고 빈 칸에는 없음. 회차·중요 저장 같은 특정 상태 표식이 아니라 저장이 있는 칸 표식이므로 두 화면 모두에 맞는 `선택`으로 바꿈 |

값 대조와 수정:

| 자산 | 키 | 원문(순정) | 공개판 | r2·r3 | r4 |
| --- | --- | --- | --- | --- | --- |
| 패키지 기본값 | `utv61o0gki7018-n35_kqw9` | `重` | `덮기` | `덮기` | `선택` (새 인덱스 147) |
| xml `languageCHT` | 같은 키 | `重` | `重` | `중` | `선택` |
| xml `languageEN` | 같은 키 | `重` | `重` | `중` | `선택` |
| xml `languageCH` | 없음 | - | - | - | 바꿀 행 없음 |

- 패키지는 `fgui_pkg.patch`로 새 문자열 `선택`을 추가하고 이 슬롯만 새 인덱스로 옮겼습니다(기존 문자열 항목 보존, `verify` 통과).
- r3 문서(`RELEASE_NOTES_v1.16-20261128-r3.md`)의 "저장·불러오기 목록 버튼 `덮기`를 `삭제`로" 문장은 사실과 달랐습니다. r3이 `삭제`로 바꾼 `utv61o0gnxw3k-n33_p9tj`는 원문 `刪`의 휴지통 삭제 버튼 키(xml-only)이고, 화면의 노란 `덮기`는 이번에 고친 `n35_kqw9`였습니다. r3 문서를 바로잡았고 `n33_p9tj`는 세 xml 표 모두 `삭제`로 유지했습니다.

적용한 데이터 행은 `translations/package-strings-r4.tsv`에 있습니다(기저: r2 배포본 자산 494d095a, r3 48행 + n35_kqw9 3행 = 51행, source는 r2 자산의 현재 값 `중`/`중`/`덮기`). `translations/display-leaks-v1.16-20261128.tsv`에도 같은 3행과 근거를 추가했고, 누적표의 source 칸은 공개판 자산 값(`重`/`重`/`덮기`)으로 맞췄습니다(순정 원문은 주석).

## 5. 공개판 `v1.16-20261128` 이후 누적 변경

r2와 r3은 공개하지 않은 내부 판이고, r4가 두 판의 변경을 모두 포함해 공개판 `v1.16-20261128` 이후의 첫 공개 후보입니다.

- 화면 잔존 중국어·오역(302개 문자열과 r3 잔여 14건, 개발자 메뉴 `Cheat_fui` 포함). 상세 표는 r3 배포 묶음 기록 4절에 있습니다.
- 영기주 교체 경고의 반대 뜻 수정, 고충 빈 칸 `없음`→`무`, 저장·불러오기 휴지통 삭제 키 `삭제`, 능력치 이름 體魄=`체백`, 무공 9번째 분류 `심법`(`KFTypeTable.bytes`), HUD 빠른 대화 글꼴 수정.
- r4에서 저장·불러오기 목록 노란 글자 `덮기`→`선택`(이번 변경의 본체).
- 대화·아이템 데이터와 세이브 변환, 저장 파일 형식은 공개판과 같습니다.

## 6. 적용·검사 기록

- `apply`(51행, 기저 `494d095a`): 적용 51, 건너뜀 0. 결과 `resources.assets` `e084745a90ed…1c38` 5,432,896 바이트, `sharedassets0.assets`는 바뀌지 않음(`f292a9f4…1308`).
- `check`(51행): `ok=true`, 실패 0, 행 문제 0, 패키지 충돌 0. `resources.assets` 3,365 객체 중 6개 변경(215·242·253·254·264·265), 객체 집합 증가·감소 0. `sharedassets0.assets` 9,555 객체 변경 0. `BookContentDataSet` 192개 바이트 동일. xml 3표 `chinese_left` 0/481·0/664·0/664. 문자열표 30행(패키지 3개, 새 문자열 27: `SaveData_fui` 1·`Cheat_fui` 24·`Common_fui` 2). `xml_vs_package` 21행 검사 중 18행 대조, 충돌 0. placeholder 불일치 0, 적용 안 된 행 0.
- 누적표 재현 시험(344행, 기저 공개판 `478748b7`): `apply` 적용 340행(이미 목표인 4행은 변경·건너뜀 제외), 건너뜀 0, 종료 코드 0. 결과 `resources.assets` `9a287978…7d5b1` 5,432,896 바이트, `sharedassets0.assets` `f292a9f4…1308`. r4 배포 자산(`e084745a…1c38`)과 문자열 대조 결과 xml 3표와 패키지 3,872키 값은 같고, 누적표에서 의도적으로 뺀 `languageEN` `erhtwtcpmxt22-n12_crjh-texts_1` 1건만 공개판 원문 `销毁灵气珠`가 남습니다(r2 내부 기저에는 이미 `영기주 파기`, 패키지가 그리는 값이 아니며 원문에 `{t0}` 토큰이 없어 행 제외). 바이트 차이는 object 264 1개입니다. 이 344행 `check`는 `pkg:StateBag_fui` 행이 이미 목표(source==korean no-op)라 object 235를 '변경 대상인데 그대로'로, 그 EN 1건을 중국어 잔존으로 보고합니다.
- `audit_package_defaults`(312 xml행, 최종 자산): `correct` 256, `stale` 23, `missing` 33, `no_value` 0. `stale` 23행은 모두 `Cheat_fui` `GetAwardLabel` 한 칸 밀림이며 값에 중국어(CJK) 0. `n35_kqw9`는 CHT·EN 두 행 모두 `correct`(패키지 값 `선택`, shares 1)입니다.
- 최종 자산 직접 읽기: `SaveData_fui` `ListItem2/n35_kqw9` text 인덱스 147 값 `선택`, xml `languageCHT`·`languageEN` 값 `선택`, `n33_p9tj`는 세 표 모두 `삭제`.
- 단위 시험: `python -m unittest tools.test_fgui_pkg tools.test_patch_assets tools.test_build_package` → 55개 통과(검증 PC에서 실행, 개발 노트북에서는 실행하지 않음). `display-leaks` 행 수 변화(341→344행: xml 310→312, pkg 30→31)에 맞춰 `test_patch_assets.py`의 기대 수를 갱신했고, `fgui_pkg`에 source==korean 행을 변경·건너뜀 없이 지나가는 시험 1개를 더했습니다.
- ZIP 검사: ZIP CRC 통과, 항목 1,161개, 미참조 payload 0, 텍스트·exe 항목의 지정 문자열 검색 0건.

## 7. 설치 시험

게임 폴더는 Steam 원본을 사본으로 떠서 444개 대상 파일(과 `BeastSaga.exe`)만 복사해 시험했고, 원본 폴더와 SaveData는 읽기만 했습니다. r3과 같은 상태 A·B를 다시 시험했습니다.

| 상태 | 시작 해시 | 설치 | 교체 | 해시 대조 | 백업 |
| --- | --- | --- | --- | --- | --- |
| A 내부 빌드 `38e33022` | res `494d095a` / shared `f292a9f4` / meta `a6d749b8` / kf `4754282e` | exit 0 | 2/444 | 444/444 | 2파일 |
| B 공개판 `v1.16-20261128` | res `478748b7` / shared `b7cfd4d3` / meta `a6d749b8` / kf `4754282e` | exit 0 | 3/444 | 444/444 | 3파일 |

- A 백업: `resources.assets`(`494d095a`)·`KFTypeTable.bytes`(`4754282e`)와 `backup_manifest.json`. B 백업: `resources.assets`(`478748b7`)·`sharedassets0.assets`(`b7cfd4d3`)·`KFTypeTable.bytes`(`4754282e`)와 `backup_manifest.json`.
- 2026-12-25 새 ZIP(`5758a8d5…61c3bd`)에서 푼 설치기로 상태 A를 다시 시험했습니다: 종료 코드 0, 적용 대상 2개/전체 444개, 2/444 교체, 설치 뒤 444/444 목표 해시 일치, 백업 2파일 해시 일치, stage 잔여 0.
- 설치 뒤 두 사본 모두 444개 대상 해시가 r4 manifest 목표와 일치했습니다. 설치된 `resources.assets`에서 `n35_kqw9`는 패키지 `선택`, xml CHT·EN `선택`, `n33_p9tj`는 세 표 `삭제`입니다.
- C(r2 최종 내부 빌드 `92adc75b`)와 D(순정 11-28) 상태 설치는 이번에 다시 하지 않았습니다(NOT_RUN). r3 기록에서 C는 metadata 해시 불일치로 거부, D는 순정 원본 자산 미확보였습니다.

## 8. r3·r4 실기 검증 요약과 NOT_RUN

기준: 2026-12-24 KST / 실기 검증 PC / Steam 2232880 / r3 커밋 `e1a9263`. 게임 화면 3840×2160, live.log 클릭은 960×540 좌표. PNG 확장자 생략.

ZIP 1,250,680,397 B SHA-256 `913a902c…`(r3) 재확인. 설치기 재실행 없이 이전 r3/live-installed.csv 444개와 대조, 원본과 다른 3개만 기존 game-patched-r3에서 복사. 실경로 실행 중 `KFTypeTable.bytes`·`resources.assets`·`sharedassets0.assets` 목표 SHA 일치(runtime.log). 원 SaveData는 분리, 별도 백업에서 복제한 시험본만 게임에 사용. Steam URI로 기동. 첫 세션 Ready=true, 창이 뜰 때 tick 341867171→342391500, 전경 60.05초 불변. 동기화 구간만 원상태와 같은 별도 사본 사용. 두 번째 실행 전 가드의 300초 무입력 조건을 기다림. idle.log, live.log 참조.

| 항목 | 판정·실측 | PNG |
| --- | --- | --- |
| 1 메뉴·기존 저장 | 합격. 저장 2 → 황우곡 단약방 Lv54 | menu, load, loadConfirm, hud |
| 2 능력치·무학 | 합격. 체백 405, 3행 3열 심법 100 | character, stats |
| 3 편성 고충 | 합격. 무 한 글자 네 변 모두 여백 확인 | party |
| 4 불러오기 | 불합격. 저장 2 노란 덮기(410,142) → “이 저장 파일을 불러올까요?” **글자와 동작 불일치**. 휴지통(452,170) → “이 저장 파일을 삭제할까요?” 합격. 둘 다 취소 | load, loadLabel, loadTrash |
| 4 저장 | r3 변경 기준 불합격. 여전히 덮기(410,229) → “이 저장 파일을 덮어쓸까요?”로 **실제 동작과는 일치**. 휴지통(451,254) → 삭제 확인 합격. 둘 다 취소 | save, saveLabel, saveTrash |
| 5 저장·목록 | 합격. 빈 슬롯 16 → 저장16, 22:36:50 황우곡 단약방, custom15.es3 생성 | pause, slot, saved |
| 6 이동·대화·빠른 대화 | 합격. 단로→약방 안쪽 이동, 고소강 대화, “왼쪽 Ctrl: 빠른 대화” 한글 정상 | hud, counter, top, speech4, speech7 |
| 6 임무 | 왼쪽 HUD 한글 판독 합격. “서풍”의 풍과 “속옷을 준다.”의 마침표가 각각 단독 줄. 하단 MainBottom_fui 해당 문구 노출은 NOT_RUN | hud |
| 8 잔존 | 배경 간판 妙手回春·配药(그림) 잔존. 능력치 왼쪽 동료 목록 뒤 임무가 겹쳐 보임. 확인한 주요 UI에 {t0=…}·□·글자 잘림 미관찰 | top, speech7, stats |
| 5 동일 사본 재시작·재로드 | 합격. PID 37116, Ready=true(302344ms), 전경 tick 343220093 60.04초 유지. 불러오기 첫 칸 저장16 확인 → 황우곡 단약방 진입 | restart, reload, reConfirm, reHud |
| 6 동료 안내 | NOT_RUN. 서삼랑 선택·아이콘 위에서도 편성/해제 KeyTip 미노출. 특성 영역 맨 아래 행 일부만 보임(스크롤 여부 미확인) | ally, allyHint |
| 7 영기주 교체·아이템 색상·지도 표식 삭제 확인·전투 | NOT_RUN. 일반 아이템·장비·지도 진입까지만. 단약방 지도 비어 있음, 세계 지도에 삭제 대상 미확인 | items, equip, map, world |
| 8 로그 | 합격(검색 범위). 두 회차 동일. r3/errors.log에도 있던 ModFramework 등록 경고 3건·Unity ArgumentNullException: Collection cannot be null 및 Curl error 42. 신규 오류 미검출 | errors1.log, errors2.log |

로그는 오류·경고 필터 발췌. ErrorLog.log absent는 Logs 하위 경로, 실제 BepInEx/ErrorLog.log는 두 번 모두 오류·예외 검색 0건(마지막 줄). 다른 경고는 r3의 제한된 발췌만으로 신규 여부 단정 불가.

### r4 실기 재검증 (2026-12-24 23:38–23:40 KST)

기준: 실기 검증 PC / Steam 2232880 / r4 ZIP SHA-256 `3268ce42…bc48f4c`(1,250,680,976 B) / 3840×2160. 실기 검증 기록의 PNG·로그 참조.

- 불러오기: 첫 페이지 8칸 모두 노란 `선택`, 넘침·겹침 없음. 저장2 선택 → “이 저장 파일을 불러올까요?” 취소. 휴지통 → “이 저장 파일을 삭제할까요?” 취소.
- 저장: 저장된 7칸에 `선택`, 빈 슬롯에는 없음. 저장2 선택 → “이 저장 파일을 덮어쓸까요?” 취소.
- 실제 불러오기·능력치·편성: 저장2 본문 → 확인 → 황우곡 단약방 Lv54 진입, 체백 405, 무학 3행 3열 심법 100, 편성 고충 네 변 여백 확인(r3-2와 동일).
- 로그: r3-2와 같은 ModFramework 등록 경고 3건·Unity ArgumentNullException·Curl error 42, BepInEx/ErrorLog.log 0건, 신규 오류·예외 미검출.
- 종료·원복: WM_CLOSE 종료, Steam 완료 뒤 원본 복귀 1,919개 일치, 68개 모두 Steam 변경 없음 처리. 시험본·예약 작업 정리, 잔존 0.
- 실제 삭제·덮어쓰기 실행과 다른 해상도는 NOT_RUN.

## 9. NOT_RUN

- r4 실기 남은 항목: 실제 삭제·덮어쓰기 실행, 다른 해상도.
- r3 실기에서 NOT_RUN이었던 항목: 하단 `MainBottom_fui` 임무 문구 노출, 동료 안내 KeyTip, 영기주 교체·아이템 색상·지도 표식 삭제 확인·전투.
- C(r2 최종 내부 빌드 `92adc75b`)와 D(순정 11-28) 상태 설치 시험.
- `38e33022` 이전 단계의 순정→r2 재현(원본 자산 미확보).
- 공개·태그·릴리스 업로드(이번 작업 범위 아님).
