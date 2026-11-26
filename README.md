Гайд по docker + Besu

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
Установку пройдя на половину, я очутился у besu  
...  
#Приватную сеть выключи, всяк сюда входящий  
#Пакеты не дойдут к тебе иначе  

`docker run hello-world` 

5. Установка BESU

`npx @consensys/besu-dev-quickstart --networkType private --outputPath ./besu-test-network --otel false --chainlens true`


6. Запуск блокчейн сети (Садыков и Литвин joined thw Project)  
`cd besu-test-network`  
`./run.sh`

C этого момента ваш ноутбук - майнинг ферма

Остановка Besu
`./stop.sh`








