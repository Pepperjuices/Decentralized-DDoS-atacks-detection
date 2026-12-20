// Подключение библиотек
const fs = require('fs'); // для работы с ФС
const solc = require('solc'); // компилятор

// 
const input = { // параметры чтения

    language:'Solidity',


    sources:{
        'AuditRegistry.sol':{content:fs.readFileSync('contracts/AuditRegistry.sol','utf8')}
    },

    settings:{
        // весрия компилятора Etherium VM
        evmVersion:'paris',

        // Что должен вернуть компилятор
        // ABI - описание интерфейса контракта
        // Bytecode — исполняемый код для развёртывания контракта
        outputSelection:{'*':{'*':['abi','evm.bytecode.object']}}
    }
};

// Компиляция
const result = JSON.parse(solc.compile(JSON.stringify(input)));

// Обоботка ошибок
for(const e of result.errors || []) console.error(e.formattedMessage);

if((result.errors || []).some(e => e.severity === 'error')) process.exit(1);

// сохранение результата
const c = result.contracts['AuditRegistry.sol'].AuditRegistry;
fs.writeFileSync('artifact.json',JSON.stringify({abi:c.abi,bytecode:'0x'+c.evm.bytecode.object},null,2));
