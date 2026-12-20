# Инструкция по развёртыванию блокчейн части

## Установка компонетов + поднятие сети Besu

*Шаги 0-2 прописаны в install.sh*

0. Удалить неофициальные (не от docker) пакеты

	`sudo apt remove $(dpkg --get-selections docker.io docker-compose docker-doc docker-buildx podman-docker containerd runc | cut -f1)`


1. Устновка оставшихся компонентов 
    `sudo apt update`
	`sudo apt install -y nodejs npm curl git`

2. Установка докера и нужных компонентов

```
#Docker's official GPG key:
sudo apt update
sudo apt install ca-certificates curl
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/debian/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
# Add the repository to Apt sources:
sudo tee /etc/apt/sources.list.d/docker.sources <<EOF
Types: deb
URIs: https://download.docker.com/linux/debian
Suites: trixie
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
EOF

sudo apt update

sudo apt install docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
```
3. проверка правильности установки (без впн и прокси, докер брезuливый челикс к этому)  
`sudo docker run hello-world`

4. Настройка прав и запуска
`sudo systemctl enable --now docker`

Добавление текущего пользователя в группу docker (чтобы постояннол не писать sudo )  
`sudo groupadd docker`  
`sudo usermod -aG docker $USER`  
`newgrp docker`  

Проверка прав (без впн и прокси, докер брезuливый челикс к этому)  

`docker run hello-world` 

5. Установка BESU

`npx @consensys/besu-dev-quickstart --networkType private --outputPath ./besu-test-network --otel false --chainlens true`


6. Запуск блокчейн сети
`cd besu-test-network`  
`./run.sh`

C этого момента ваш ноутбук - майнинг ферма

Остановка Besu
`./stop.sh`


### Проверки

#### Chain ID
```
curl -s -X POST http://localhost:8545 \
  -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","method":"eth_chainId","params":[],"id":1}'
```

#### Проверка генерации блоков
```
curl -s -X POST http://localhost:8545 \
  -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","method":"eth_blockNumber","params":[],"id":1}'
```

#### Проверка четырёх валидаторов

```
curl -s -X POST http://localhost:8545 \
  -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","method":"qbft_getValidatorsByBlockNumber","params":["latest"],"id":1}'
```

В результате должны быть четыре адреса валидаторов.

## Блокчейн

### Установка зависимотей и прав

```
cd blockchain-mvp

sudo apt install -y python3 python3-venv

python3 -m venv .venv
source .venv/bin/activate

pip install -r requirements-blockchain.txt

cp .env.example .env
chmod 600 .env
```

В .env установить приватный ключ валидатора

<span style="color:red">НЕ ВЫКЛАДЫВАТЬ ПРИВАТНЫЙ КЛЮЧ В github</span>

### Проверка тестовго подлючения

`python test_connection.py`


### Компиляция и деплой смарконтракта
```
npm install --no-save solc@0.8.24
node compile.cjs
```
Проверка компиляя
```
ls -lh artifact.json
cat artifact.json
```

Деплой

`python deploy.py`

В результате появятся 2 файлы:
	*artifact.json* - в нём ABI и bytecode
	*deployment.json* - в нём адрес контракта, ABI, Chain ID, транзакция деплоя и номер блока


Проверка деплоя

`ls -lh artifact.json deployment.json`

Доп проверка деплоя на python

```
from blockchain import connect, contract

w3 = connect()
c = contract(w3)

print("Contract:", c.address)

print("Chain ID:", w3.eth.chain_id)

print("Block:", w3.eth.block_number)

print("Bytecode size:", len(w3.eth.get_code(c.address)))

print("Audit count:", c.functions.auditCount().call())
```











