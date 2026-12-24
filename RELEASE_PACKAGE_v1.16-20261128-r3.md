# 배포 묶음 기록 v1.16-20261128-r3

내부 기록입니다. 사용자에게 보이는 변경 내역은 [RELEASE_NOTES_v1.16-20261128-r3.md](RELEASE_NOTES_v1.16-20261128-r3.md)에 있습니다.

## 1. ZIP 정체성

| 항목 | 값 |
| --- | --- |
| 파일 | `Beast-Saga-Korean-Patch-v1.16-20261128-r3.zip` |
| 크기 | 1,250,680,397 바이트 |
| SHA-256 | `913a902c067fe2d3a0865df7d381bbe25d13d84718e4f1199eb897d5ea9bfd20` |
| manifest | 1,009,788 바이트, SHA-256 `94df38cf5213987706745e243ad9067f976b906be20eccdcb5ee57bce183ff36` |
| ZIP 항목 수 | 1,161 (상위 폴더 1개 `Beast-Saga-Korean-Patch-v1.16-20261128-r3`) |
| 대상 파일 수 | 444 (`file_count`) |
| 대상 총 바이트 | 4,117,895,062 |
| 차분 총 바이트 | 1,249,857,216 (payload 1,151개, 미사용 0, 이름 형식 오류 0) |
| 버전 / 생성 시각 | `v1.16-20261128-r3` / `2026-12-24T10:25:21+09:00` |
| 게임 | 1.16 / 빌드 `26994564` |
| 바탕 묶음 | `base_package.zip_sha256` = `38e33022bad4831ab53d79f5691a51ad54767064fc8f7703d7d5d001f384831a` |

바탕 묶음 이름(`base_package.name`)은 이전 manifest의 `base_package`를 이어받아 `Beast Saga 한국어 패치 v0.98(임시)`로 적혀 있습니다.

## 2. 직전 묶음과의 연결

- 이번 ZIP은 **공개하지 않은 내부 빌드** `v1.16-20261128-r2`(ZIP SHA `38e33022…f384831a`, 1,250,670,229 바이트)를 입력으로 다시 만든 것입니다. 직전 공개판은 `v1.16-20261128`이고, 내부 빌드 `92adc75b`도 공개하지 않았습니다.
- 바탕 묶음 안에서 바뀐 항목은 2개입니다.

| 항목 | 이전 목표 | 새 목표 | 차분 |
| --- | --- | --- | --- |
| `BeastSaga_Data/resources.assets` | `494d095a…0f3ff3` (5,432,296) | `5d618921…83289a` (5,432,872) | `8381a468…bd3d89.vcdiff` 7,734 바이트 |
| `BeastSaga_Data/StreamingAssets/KFTypeTable.bytes` | `4754282e…457b53` (2,462) | `3d745c4e…5ef64e` (2,462) | `f8a5aa52…5fde24d.vcdiff` 339 바이트 |

- `global-metadata.dat` 목표는 `a6d749b8…`으로 공개판 설치 상태와 같습니다(이번 ZIP은 이 파일을 바꾸지 않습니다). `sharedassets0.assets` 목표도 `f292a9f4…` 그대로입니다.
- `resources.assets` 차분 사슬: `0d8f2f11`(순정) → `478748b7`(공개판) → `494d095a`(내부 빌드) → `5d618921`(이번). `KFTypeTable.bytes`: `9a370f8d`(순정) → `4754282e` → `3d745c4e`, `4754282e` → `3d745c4e`.

## 3. 내부 구성

`.korean_patch_data/`: manifest 1,009,788, `install.ps1` 20,872, `xdelta3.exe` 336,896, `SaveActorMigrator.exe` 15,872, `actor_key_map.tsv` 31,164, `display_map.tsv` 75,414, `THIRD_PARTY_NOTICES.txt` 2,764, `xdelta3_README.md` 2,316, payload 1,151개. 상위 폴더에 `읽어주세요.txt`(3,102)와 `한국어패치_설치.cmd`(755).

## 4. 화면 잔존 14건 처리

기준 자산은 내부 빌드 `494d095a`이고, 표(문자열표+세 xml 표) 대조 결과는 `check`의 `xml_vs_package` 16행 검사에서 충돌 0입니다.

| # | 키 | 위치 | 처리 |
| --- | --- | --- | --- |
| 1 | `t5xoh1wyx18yr-n0_x18y` | 하단 임무 표시(`MainBottom_fui`) | EN 행의 `[size=16]`·공백을 패키지 문구(`[size=20]`)에 맞춤 |
| 2 | `uxjz93cwti0ohg3p-n2_ti0o` | 동료 편성/해제 안내(`StateBag_fui` KeyTip) | EN 행에 `/숨기기` 추가 |
| 3-6 | `erhtwtcpmxt22-n12_crjh`(+`-texts_0/1/def`) | 영기주 교체 경고 | 패키지의 '파기' 경고를 표준으로 두고 CH/EN/CHT 맞춤. `-texts_1` EN 행은 원문에 `{t0}` 토큰이 없어 적용 불가로 제외 |
| 7 | `m65pegovjdy41-n8_eizl-texts_1` | 고충 사육 | CHT `고충` → `고독충` |
| 8 | `i3qp7bhwi6367-n1_i636` | 화면 선택 안내(`Wheel_fui` JoyTip) | 패키지 문구(`돌려 화면 선택, 놓으면`)를 표준으로 두고 CHT 행을 맞춤 |
| 9 | `ecwq60wfq6lw3-n5_q6lw` | 소모품 | 순정 CHT·패키지 모두 `用品` → 패키지 `소모품` 유지, EN 행만 정정 |
| 10-12 | `ej741r14hqv7g2x-n37_hqv7` | `Common_fui` 문자열 51 | 體魄 → `체백:{t0=00}`으로 CH·EN·CHT·패키지 통일(아래 5절) |
| 13 | `ej741r14mxtqg3a-n5_pnme` | `Common_fui` 문자열 750 | 한 글자 폭 칸이라 `무` 유지, 이 요소만 새 문자열로 분리 |
| 14 | `uxjz93cwnxw31-n50_lfnw` | `StateBag_fui` 문자열 161 | 순정 원문 `體魄：`이 이미 `체백:`으로 옮겨져 있어 그대로(바꿀 행 없음) |

개발자 메뉴(`Cheat_fui`) 문자열표에 남아 있던 중국어(`aTextInput和中文RequestFocus();`)도 패키지 행으로 바꿨습니다. 검사한 표시값 범위(xml 3표의 값과 `audit_package_defaults`가 최종 자산 310개 xml행 가운데 대조한 패키지 값)에서는 중국어(CJK) 0을 확인했습니다. CH·EN 행이 한 칸씩 밀린 26개 키(`CHEAT_SHIFTED`)는 CHT 문구를 적용하고 `PACKAGE_EXCEPTIONS`로 기록합니다.

## 5. 體魄 = `체백`

근거: 리드 확인(실기 능력치 화면 `역도·체백·감지·경맥·영교 405, 속도 200`, 게임 자료 `체백 40 판정`, 공개 세이브 에디터 `PhysicalPower=체백`).

순정 자산(`0d8f2f11`)의 패키지 문자열표와 `languageCH/CHT/EN` 표에서 `體魄`·`体魄`을 모두 찾으면 두 요소가 전부입니다.

| 요소 | 원문 | 문자열표 | 처리 |
| --- | --- | --- | --- |
| `ej741r14hqv7g2x-n37_hqv7` | CHT `體魄：{t0=00}`, CH·EN `体魄：{t0=00}` | `Common_fui` 51 `体魄：{t0=00}` (shares 1) | 네 곳 모두 `체백:{t0=00}` |
| `uxjz93cwnxw31-n50_lfnw` | CHT `體魄：`, CH·EN `体魄：` | `StateBag_fui` 161 `体魄：` (shares 1) | v0.9.8이 이미 `체백:`으로 옮김 → 그대로 |

`體魄`을 `체력`으로 옮긴 다른 요소는 없습니다(`체력`으로 남은 문구의 원문은 體魄이 아님).

## 6. 무공 9번째 이름 `심법`

두 곳에 따로 존재합니다.

- `StreamingAssets/KFTypeTable.bytes`: 목록이 그리는 값. 순정 `9a370f8d` → `4754282e`(공개판, 721바이트 단계) → `3d745c4e`(이번, 339바이트 단계). 9번째 행 `name2`(오프셋 2450, 6바이트)만 `마음`→`심법`, 파일 크기 2,462바이트와 길이표 유지.
- `il2cpp_data/Metadata/global-metadata.dat`: 같은 리터럴 3곳(오프셋 14926586·17894226·18709018). 공개판 목표 `a6d749b8`에 `마음`이 그대로 있고, 이번 ZIP의 목표도 `a6d749b8`입니다(변경 없음).

즉 공개판에서 화면에 `마음`으로 보인 까닭은 목록이 읽는 표가 고쳐지지 않았기 때문이고, 이번 ZIP은 표만 고쳤습니다. `global-metadata.dat` 수정은 이번 묶음에 들어 있지 않습니다. 화면 확인은 NOT_RUN입니다.

## 7. 설치 시험

게임 폴더는 Steam 원본을 사본으로 떠서 시험했고, 원본 폴더는 읽기만 했습니다.

| 상태 | 시작 해시 | 설치 | 교체 | 해시 대조 | 백업 |
| --- | --- | --- | --- | --- | --- |
| A 내부 빌드 `38e33022` | res `494d095a` / shared `f292a9f4` / meta `a6d749b8` / kf `4754282e` | exit 0 | 2/444 | 444/444 | 2파일 |
| B 공개판 `v1.16-20261128` | res `478748b7` / shared `b7cfd4d3` / meta `a6d749b8` / kf `4754282e` | exit 0 | 3/444 | 444/444 | 3파일 |
| C 내부 빌드 `92adc75b`(공개 안 함) | res `b8c06c6b` / shared `f292a9f4` / meta `993569aa` | exit 1 (거부) | 0 | 441/444, 백업 미생성 | 미생성 |
| D 순정 11-28 | res `0d8f2f11` / shared `4d8d1997` | NOT_RUN | - | - | - |

C는 `global-metadata.dat`(`993569aa…`)와 `resources.assets`(`b8c06c6b…`)가 지원하지 않는 버전이라 설치기가 거부합니다(manifest 지원 추가 없음). D는 순정 원본 자산을 확보하지 못해 시험하지 못했습니다.

설치 뒤 상태 확인(사본 A·B 공통): 세 xml 표 모두 `체백:{t0=00}`·`체백:`, `Common_fui` 문자열(51→새 인덱스 1063, shares 1) `체백:{t0=00}`, `StateBag_fui` 161 `체백:`, `KFTypeTable.bytes` 9번째 행 `심법`, `global-metadata.dat` 3곳 `마음`(공개판과 같음).

## 8. 적용·검사 기록

- `apply`(48행, 기저 `494d095a`): 적용 48, 건너뜀 0. 결과 `resources.assets` `5d618921…83289a` 5,432,872 바이트, `sharedassets0.assets`는 바뀌지 않음(`f292a9f4…1308`).
- `check`(48행): `ok=true`, 실패 0, 행 문제 0, 패키지 충돌 0. `resources.assets` 3,365 객체 중 5개 변경(242·253·254·264·265), 객체 집합 증가·감소 0. `sharedassets0.assets` 9,555 객체 변경 0. `BookContentDataSet` 192개 바이트 동일. xml 3표 `chinese_left` 0/664·481·664. 문자열표 29행(패키지 2개, 새 문자열 26: `Cheat_fui` 24·`Common_fui` 2). `xml_vs_package` 16행 검사 충돌 0. 토큰 불일치 0.
- `audit_package_defaults`(310 xml행, 최종 자산): `correct` 254, `stale` 23, `missing` 33, `no_value` 0. `stale` 23행은 모두 `Cheat_fui` `GetAwardLabel` 한 칸 밀림이며 값에 중국어(CJK) 0.
- 단위 시험: `python -m unittest tools.test_fgui_pkg tools.test_patch_assets tools.test_build_package` → 54개 통과(검증 PC에서 실행; 개발 노트북에서는 실행하지 않음).

## 9. NOT_RUN

- 게임 실행 후 화면 확인(체백·심법·소모품·고충 사육·영기주 경고·색 선택·지도 삭제 확인·개발자 메뉴 표기).
- D(순정 11-28) 상태 설치 시험(순정 원본 자산 미확보).
- `38e33022` 이전 단계의 순정→r2 재현(원본 자산 미확보).
- 공개·태그·릴리스 업로드(이번 작업 범위 아님).
