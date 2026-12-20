// SPDX-License-Identifier: MIT
pragma solidity 0.8.24; // Версия Solidity ддя компиляции

contract AuditRegistry { // Объявление smart-контракта (как класс)
    struct Audit { 
        bytes32 fileHash; 
        bytes32 reportHash; 
    }

    uint256 public auditCount; // кол-во зарегистрированных аудитов
    
    // хранилище с сопоставлением номера аудтиа с хэшами
    mapping(uint256 => Audit) private audits; 

    
    event AuditRegistered( 
        uint256 indexed auditId, 
        bytes32 fileHash,
        bytes32 reportHash
    );

    // запись данных
    function registerAudit(bytes32 fileHash, bytes32 reportHash)
        external returns (uint256 id) {
            id = ++auditCount;
            audits[id] = Audit(fileHash, reportHash);
            emit AuditRegistered(id, fileHash, reportHash); // генерация события 
        }

    
    function getAudit(uint256 id) // только чтение состаяния контракта
        external view returns (bytes32, bytes32) {
            require(id > 0 && id <= auditCount, "Unknown audit");
            Audit storage a = audits[id];
            return (a.fileHash, a.reportHash);
        }
}
