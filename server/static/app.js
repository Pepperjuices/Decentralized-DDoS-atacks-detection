"use strict";

const MAX_FILE_SIZE = 10 * 1024 * 1024;

const uploadForm = document.getElementById("upload-form");
const fileInput = document.getElementById("log-file");
const fileIdInput = document.getElementById("file-id");

const statusOutput = document.getElementById("status");
const serviceInfo = document.getElementById("service-info");

const metadataOutput = document.getElementById("metadata-output");
const reportOutput = document.getElementById("report-output");
const reportSummary = document.getElementById("report-summary");

const localOutput = document.getElementById("local-output");
const blockchainOutput = document.getElementById("blockchain-output");

const loadButton = document.getElementById("load-button");
const localButton = document.getElementById("verify-local");
const blockchainButton = document.getElementById("verify-blockchain");
function setStatus(message, style = "") {
    statusOutput.textContent = message;
    statusOutput.className = style;
}

function showJSON(element, data) {
    element.textContent = JSON.stringify(data, null, 2);
}

function clearResults() {
    metadataOutput.textContent = "Нет данных";
    reportOutput.textContent = "Нет данных";
    reportSummary.textContent = "Нет данных";
    reportSummary.className = "";

    localOutput.textContent = "Проверка не выполнена";
    blockchainOutput.textContent = "Проверка не выполнена";

    localOutput.className = "";
    blockchainOutput.className = "";
}
async function requestJSON(url, options = {}) {
    const response = await fetch(url, {
        cache: "no-store",
        ...options
    });

    if (!response.ok) {
        throw new Error(
            `Сервер вернул HTTP ${response.status}`
        );
    }

    let data;

    try {
        data = await response.json();
    } catch {
        throw new Error("Сервер вернул некорректный JSON");
    }

    if (
        data === null ||
        typeof data !== "object" ||
        Array.isArray(data)
    ) {
        throw new Error("Некорректная структура ответа API");
    }

    return data;
}
let busy = false;

async function runTask(task) {
    if (busy) {
        return;
    }

    busy = true;

    const controls = document.querySelectorAll(
        "button, input"
    );

    controls.forEach(control => {
        control.disabled = true;
    });

    setStatus("Выполняется операция...");

    try {
        await task();
    } catch (error) {
        setStatus(error.message, "error");
    } finally {
        busy = false;

        controls.forEach(control => {
            control.disabled = false;
        });
    }
}
function validateFileId(value) {
    const fileId = value.trim().toLowerCase();

    const uuidPattern =
        /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

    if (!uuidPattern.test(fileId)) {
        throw new Error("Введите корректный UUID");
    }

    return fileId;
}
function showReport(report) {
    if (
        typeof report.model !== "string" ||
        typeof report.suspicious !== "boolean" ||
        !Number.isInteger(report.total_requests) ||
        report.total_requests < 0 ||
        !Array.isArray(report.anomalies)
    ) {
        throw new Error("Некорректная структура AI-отчёта");
    }

    const verdict = report.suspicious
        ? "Обнаружены аномалии"
        : "Аномалии не обнаружены";

    reportSummary.textContent =
        `${verdict} | ` +
        `Запросов: ${report.total_requests} | ` +
        `Интервалов с аномалиями: ${report.anomalies.length} | ` +
        `Модель: ${report.model} | ` +
        `Целостность отчёта проверяется отдельно`;

    reportSummary.className = report.suspicious
        ? "warning"
        : "";

    showJSON(reportOutput, report);
}
async function loadDetails(fileId) {
    const safeId = encodeURIComponent(fileId);

    const metadata = await requestJSON(
        `/api/metadata/${safeId}`
    );

    showJSON(metadataOutput, metadata);

    const report = await requestJSON(
        `/api/report/${safeId}`
    );

    showReport(report);
}
uploadForm.addEventListener("submit", event => {
    event.preventDefault();

    runTask(async () => {
        const file = fileInput.files[0];

        if (!file) {
            throw new Error("Выберите файл");
        }

        if (!file.name.toLowerCase().endsWith(".log")) {
            throw new Error("Разрешены только файлы .log");
        }

        if (file.size === 0) {
            throw new Error("Файл пуст");
        }

        if (file.size > MAX_FILE_SIZE) {
            throw new Error("Размер файла превышает 10 МиБ");
        }

        const formData = new FormData();

        formData.append("file", file);

        clearResults();
        fileIdInput.value = "";

        setStatus("Загрузка и AI-анализ...");

        let result;

        try {
            result = await requestJSON("/api/upload", {
                method: "POST",
                body: formData
            });
        } catch (error) {
            throw new Error(
                `Загрузка не подтверждена: ${error.message}`
            );
        }

        const fileId = validateFileId(result.file_id);

        fileIdInput.value = fileId;

        try {
            await loadDetails(fileId);

            setStatus(
                "Журнал загружен. Отчёт получен.",
                "success"
            );
        } catch (error) {
            setStatus(
                `Журнал загружен, UUID получен, но не удалось ` +
                `получить все данные: ${error.message}`,
                "warning"
            );
        }
    });
});
function integrityLabel(value) {
    if (value === true) {
        return "Хеш совпадает";
    }

    if (value === false) {
        return "Целостность нарушена";
    }

    return "Целостность не подтверждена";
}
function showVerification(element, data, source) {
    if (data.verification_source !== source) {
        throw new Error(
            "Неожиданный источник эталонных хешей"
        );
    }

    const lines = [
        `Журнал: ${integrityLabel(data.file_integrity)}`,
        `AI-отчёт: ${integrityLabel(data.report_integrity)}`
    ];

    if (source === "mock_registry") {
        lines.push(
            "Источник: Mock Blockchain (симуляция)"
        );
    } else {
        lines.push("Источник: локальные метаданные");
    }

    const confirmed =
        data.overall_integrity === true &&
        data.file_integrity === true &&
        data.report_integrity === true;

    const violated =
        data.overall_integrity === false ||
        data.file_integrity === false ||
        data.report_integrity === false;

    if (violated) {
        lines.push("Итог: целостность нарушена");
        element.className = "error";
    } else if (confirmed) {
        lines.push("Итог: оба хеша совпадают");
        element.className = "success";
    } else {
        lines.push("Итог: целостность не подтверждена");
        element.className = "warning";
    }

    lines.push("");
    lines.push(JSON.stringify(data, null, 2));

    element.textContent = lines.join("\n");
}
localButton.addEventListener("click", () => {
    runTask(async () => {
        localOutput.textContent = "Проверка не завершена";
        localOutput.className = "warning";

        const fileId = validateFileId(fileIdInput.value);

        const result = await requestJSON(
            `/api/verify-local/${encodeURIComponent(fileId)}`
        );

        showVerification(
            localOutput,
            result,
            "local_metadata"
        );

        setStatus("Локальная проверка выполнена");
    });
});

blockchainButton.addEventListener("click", () => {
    runTask(async () => {
        blockchainOutput.textContent = "Проверка не завершена";
        blockchainOutput.className = "warning";

        const fileId = validateFileId(fileIdInput.value);

        const result = await requestJSON(
            `/api/verify/${encodeURIComponent(fileId)}`
        );

        showVerification(
            blockchainOutput,
            result,
            "mock_registry"
        );

        setStatus("Проверка по Mock Blockchain выполнена");
    });
});
loadButton.addEventListener("click", () => {
    runTask(async () => {
        clearResults();

        const fileId = validateFileId(fileIdInput.value);

        await loadDetails(fileId);

        setStatus("Метаданные и отчёт получены", "success");
    });
});

fileIdInput.addEventListener("input", () => {
    clearResults();
    setStatus("");
});

async function loadServiceInfo() {
    try {
        const info = await requestJSON("/api/info");

        showJSON(serviceInfo, info);
    } catch (error) {
        serviceInfo.textContent =
            `Не удалось получить состояние: ${error.message}`;
    }
}

loadServiceInfo();