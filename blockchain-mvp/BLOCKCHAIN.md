# DDoS Log Audit — Blockchain

## A. Окружение и сеть
Используется существующий Besu Developer Quickstart: четыре QBFT-валидатора и отдельный RPC-узел. QBFT — византийский отказоустойчивый консенсус; четыре валидатора допускают отказ одного, для подтверждения требуется кворум из трёх. Только учебная локальная сеть.

В каталоге сети: `docker compose version`, `docker compose ps`, `free -h`. Ориентир RAM — 6 ГБ для Docker. Если сеть остановлена, выполнить `./run.sh`. Не генерировать сеть заново. Проверить `docker compose config --services` и `docker compose config` (не публиковать вывод с ключами). RPC по умолчанию http://127.0.0.1:8545. В compose ограничить публикацию RPC и иных учебных HTTP-портов адресом 127.0.0.1 (например, `127.0.0.1:8545:8545`); не открывать их в интернет. Проверить, что RPC API включает ETH, NET, WEB3, QBFT (добавить QBFT к существующему списку при необходимости и применить конфигурацию). Сохранить compose и genesis без секретов; не коммитить каталог Quickstart целиком.

В каталоге этого комплекта (файлы можно перенести в корень общего Python-проекта, сохраняя относительные пути):

```bash
sudo apt install -y python3 python3-venv
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-blockchain.txt
cp .env.example .env
chmod 600 .env
```

В `.env` установить `BESU_PRIVATE_KEY` из учебной предфинансированной учётной записи Quickstart (см. сгенерированный README/keys или официальный гайд, раздел accountPrivateKey). Не использовать ключ валидатора или реальный кошелёк. Не передавать ключ в чат или Git. Проверить, что `.env` игнорируется командой `git check-ignore .env` в репозитории. При интеграции объединить правила .gitignore, не заменять существующие.

```bash
python test_connection.py
```

Скрипт проверяет Chain ID, четыре адреса валидаторов, рост блоков и подтверждение подписанной транзакции. При ошибке баланса проверить, что выбран именно предфинансированный аккаунт; при ошибке QBFT проверить список RPC API.

## B. Компиляция и деплой
В каталоге комплекта:

```bash
npm install --no-save solc@0.8.24
node compile.cjs
python deploy.py
```

Компилятор использует EVM Paris для совместимости со старыми genesis. `artifact.json` содержит ABI и bytecode. `deployment.json` содержит ABI, адрес, Chain ID, genesis hash, хеш и блок деплоя; хранить вместе с данными сети. Деплой выполняется один раз, повторный запуск защищён от перезаписи deployment.json. Если сеть сознательно пересоздана, архивировать прежний deployment.json и только затем выполнить новый деплой.

## API для backend

```python
from blockchain import register_audit, get_audit, BlockchainError
from hashlib import sha256
from pathlib import Path

f = sha256(Path('data/uploads/example.log').read_bytes()).hexdigest()
r = sha256(Path('data/reports/example.json').read_bytes()).hexdigest()
result = register_audit(f, r)
# result: {audit_id: int, transaction_hash: str (0x...), block_number: int}
stored = get_audit(result['audit_id'])
# stored: {file_hash: str, report_hash: str} (64 hex, lowercase, no 0x)
assert stored == {'file_hash': f, 'report_hash': r}
```

Хеши вычисляются по фактически сохранённым байтам; blockchain.py принимает bytes длиной 32 или hex из 64 символов (опционально 0x). Backend отвечает за один вызов на загрузку, хранение audit_id и обработку BlockchainError как ошибки, не как успеха. Некорректные параметры вызывают ValueError. После неопределённого подтверждения нельзя автоматически повторять транзакцию: сначала проверить её хеш. Контракт append-only; одинаковые хеши разных загрузок допустимы, запись определяется уникальным ID. Доступ к регистрации не ограничен на уровне контракта (учебный локальный прототип, не production).

## C. Тесты и демонстрация

```bash
python test_audit.py
```

Сохранит demo-result.json, выведет ID, хеш транзакции, блок, два SHA-256 и проверит совпадение, receipt.status и имитацию недоступности RPC. Для проверки реального отказа и перезапуска из каталога сети выполнить `docker compose stop`, затем из каталога Python-компонента `python test_audit.py --read-only` (ожидается BlockchainError, ненулевой exit code). В каталоге сети выполнить `docker compose start`, дождаться роста блоков и повторить `python test_audit.py --read-only`: прежняя запись должна читаться без нового деплоя. Не использовать `down -v`, remove.sh или удаление каталогов данных. При остановке/запуске сохраняются контейнеры и их данные.

Для защиты показать docker compose ps, вывод test_connection.py и test_audit.py --read-only, найти транзакцию в обозревателе Quickstart при желании. Проверки реальной сети должны быть выполнены на машине проекта; этот комплект не содержит существующую конфигурацию Besu или секреты.

Документация: https://docs.besu-eth.org/private-networks/tutorials/quickstart ; https://docs.besu-eth.org/private-networks/how-to/configure/consensus/qbft ; https://web3py.readthedocs.io/en/v7.14.1/
