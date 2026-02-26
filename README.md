# 특정 Resource Group 비용 리포트

이 도구는 Azure Cost Management를 조회하여 **지정한 Resource Group**의 비용을 다음 기준으로 그룹화해 리포트를 생성합니다.

- Resource Group
- Resource Name
- Service Name
- Meter Name

CSV와 XLSX로 모두 저장되며, 파일명 뒤에 `from/to` 날짜가 붙습니다.

## 사전 준비

- Python 3.9+
- 비용 데이터 조회 권한 (Cost Management Reader 이상)
- `DefaultAzureCredential` 인증 가능 상태
- Azure CLI 설치 및 로그인 (로컬 `az login` 사용 시)

```powershell
winget install -e --id Microsoft.AzureCLI
```

설치 후 `az` 명령이 인식되지 않으면 PowerShell을 새로 열어 PATH를 갱신합니다.
그래도 안 되면 사용자 PATH에 CLI 경로를 영구 등록하세요.

```powershell
$cliPath = "C:\Program Files\Microsoft SDKs\Azure\CLI2\wbin"
setx PATH "$env:PATH;$cliPath"
```

로그인:

```powershell
az login
```

브라우저가 안 뜨면 디바이스 코드 방식:

```powershell
az login --use-device-code
```

## 설치

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## 사용법

```powershell
python cost_report.py --subscription-name <SUBSCRIPTION_NAME> --resource-group <RG_NAME>
```

옵션:

- `--from`, `--to`: `YYYYMMDD` 형식
- `--to` 미지정 시: 오늘 날짜 사용
- `--from` 미지정 시: `20260219` 기본값 사용
- `--subscription-name`은 Azure 구독 이름 기준으로 조회합니다.

예시:

```powershell
python cost_report.py --subscription-name My-Subscription --resource-group my-rg --from 20260201 --to 20260220
```

## 출력

결과 파일은 `output/` 폴더에 다음과 같이 생성됩니다.

- `cost_report_20260201_20260220.csv`
- `cost_report_20260201_20260220.xlsx`

## 참고

- 쿼리는 `ActualCost`와 일 단위(`Daily`) granularity를 사용합니다.
- 통화와 합계 값은 구독 설정에 따라 달라질 수 있습니다.
