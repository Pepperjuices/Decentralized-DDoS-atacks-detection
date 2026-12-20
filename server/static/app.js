
"use strict";

const MAX_FILE_SIZE = 10 * 1024 * 1024;

const el = id => document.getElementById(id);

const fileInput = el("log-file");
const fileIdInput = el("file-id");
const dropZone = el("drop-zone");
const uploadButton = el("upload-button");

let selectedFile = null;
let busy = false;
let activeBlockchainMode = null;

function setChip(id, message, state = "neutral") {
    const element = el(id);

    element.textContent = message;
    element.className = `chip ${state}`;
}

function setStatus(message, state = "") {
    el("status").textContent = message;
    el("status").className = `message ${state}`;
}

function showJSON(id, data) {
    el(id).textContent = JSON.stringify(data, null, 2);
}

function updateControls() {
    document.querySelectorAll("button, input").forEach(control => {
        control.disabled = busy;
    });

    uploadButton.disabled = busy || selectedFile === null;

    dropZone.setAttribute("aria-disabled", String(busy));
}

async function runTask(task) {
    if (busy) return;

    busy = true;
    updateControls();
    setStatus("Выполняется операция...");

    try {
        await task();
    } catch (error) {
        setStatus(error.message, "bad");
    } finally {
        busy = false;
        updateControls();
    }
}

function validateFileId(value) {
    if (typeof value !== "string") {
        throw new Error("UUID отсутствует");
    }

    const uuid = value.trim().toLowerCase();

    const pattern =
        /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

    if (!pattern.test(uuid)) {
        throw new Error("Введите корректный UUID");
    }

    return uuid;
}


async function requestJSON(url, options = {}) {
    const {
        method = "GET",
        body,
        timeoutMs = 15000
    } = options;

    const controller = new AbortController();

    const timer = setTimeout(() => {
        controller.abort();
    }, timeoutMs);

    try {
        const response = await fetch(url, {
            method,
            body,
            cache: "no-store",
            signal: controller.signal
        });

        if (!response.ok) {
            const error = new Error(`Сервер вернул HTTP ${response.status}`);
            try {
                const payload = await response.json();
                if (typeof payload?.detail?.file_id === "string") {
                    error.fileId = validateFileId(payload.detail.file_id);
                }
            } catch {
                // A non-JSON error still keeps the HTTP status.
            }
            throw error;
        }

        let data;

        try {
            data = await response.json();
        } catch {
            throw new Error("Некорректный JSON в ответе сервера");
        }

        if (
            data === null ||
            typeof data !== "object" ||
            Array.isArray(data)
        ) {
            throw new Error("Некорректная структура ответа API");
        }

        return data;
    } catch (error) {
        if (controller.signal.aborted) {
            throw new Error("Превышено время ожидания ответа");
        }

        if (error instanceof TypeError) {
            throw new Error("Не удалось связаться с сервером");
        }

        throw error;
    } finally {
        clearTimeout(timer);
    }
}


function validateFile(file) {
    if (!file) {
        throw new Error("Файл не выбран");
    }

    if (!file.name.toLowerCase().endsWith(".log")) {
        throw new Error("Разрешены только файлы .log");
    }

    if (file.size === 0) {
        throw new Error("Файл пуст");
    }

    if (file.size > MAX_FILE_SIZE) {
        throw new Error("Размер превышает 10 МиБ");
    }
}

function clearSelection() {
    selectedFile = null;
    fileInput.value = "";
    el("selected-file").textContent = "Файл не выбран";
    updateControls();
}

function selectFiles(files) {
    if (busy) return;

    clearSelection();

    try {
        if (files.length !== 1) {
            throw new Error("Выберите ровно один файл");
        }

        const file = files[0];

        validateFile(file);

        selectedFile = file;

        const size = (file.size / 1024).toFixed(1);

        el("selected-file").textContent =
            `${file.name} — ${size} КиБ`;

        setStatus("Файл готов к загрузке", "good");
    } catch (error) {
        el("selected-file").textContent = error.message;
        setStatus(error.message, "bad");
    } finally {
        updateControls();
    }
}

el("choose-file").addEventListener("click", () => {
    if (!busy) {
        fileInput.value = "";
        fileInput.click();
    }
});

fileInput.addEventListener("change", () => {
    const files = Array.from(fileInput.files);
    selectFiles(files);
});

dropZone.addEventListener("dragover", event => {
    event.preventDefault();

    if (!busy) {
        dropZone.classList.add("dragging");
    }
});

dropZone.addEventListener("dragleave", event => {
    if (!dropZone.contains(event.relatedTarget)) {
        dropZone.classList.remove("dragging");
    }
});

dropZone.addEventListener("drop", event => {
    event.preventDefault();

    dropZone.classList.remove("dragging");

    if (busy) return;

    const files = Array.from(event.dataTransfer.files);

    selectFiles(files);
});

// Не позволяем браузеру случайно открыть файл,
// брошенный вне области загрузки.
window.addEventListener("dragover", event => {
    if (Array.from(event.dataTransfer?.types || []).includes("Files")) {
        event.preventDefault();
    }
});

window.addEventListener("drop", event => {
    if (Array.from(event.dataTransfer?.types || []).includes("Files")) {
        event.preventDefault();
    }
});


const localCheck = {
    state: "local-state",
    summary: "local-summary",
    output: "local-output",
    endpoint: "verify-local",
    source: "local_metadata"
};

const blockchainCheck = {
    state: "chain-verify-state",
    summary: "blockchain-summary",
    output: "blockchain-output",
    endpoint: "verify",
    source: "mock_registry"
};

function resetCheck(check) {
    setChip(check.state, "Не проверено");

    el(check.summary).textContent =
        "Проверка не выполнялась.";

    el(check.output).textContent = "Нет данных";
}

function clearResults() {
    setChip("report-state", "Нет данных");
    setChip("metadata-state", "Нет данных");

    el("total-requests").textContent = "—";
    el("anomaly-count").textContent = "—";
    el("model-name").textContent = "—";

    el("report-summary").textContent = "Отчёт ещё не получен.";
    el("report-output").textContent = "Нет данных";
    el("metadata-output").textContent = "Нет данных";

    resetCheck(localCheck);
    resetCheck(blockchainCheck);
}

function showReport(report) {
    if (
        typeof report.model !== "string" ||
        typeof report.suspicious !== "boolean" ||
        !Array.isArray(report.anomalies) ||
        !Number.isInteger(report.total_requests) ||
        report.total_requests < 0
    ) {
        throw new Error("Некорректная структура AI-отчёта");
    }

    el("model-name").textContent = report.model;
    el("total-requests").textContent = report.total_requests;
    el("anomaly-count").textContent = report.anomalies.length;

    if (report.suspicious) {
        setChip("report-state", "Аномалии обнаружены", "warn");
    } else {
        setChip("report-state", "Аномалии не обнаружены", "good");
    }

    el("report-summary").textContent =
        "Вердикт модели. Целостность проверяется отдельно.";

    showJSON("report-output", report);
}

async function loadDetails(fileId) {
    const safeId = encodeURIComponent(fileId);

    setChip("metadata-state", "Загрузка...");
    setChip("report-state", "Загрузка...");

    const metadataTask = requestJSON(`/api/metadata/${safeId}`)
        .then(metadata => {
            if (validateFileId(metadata.file_id) !== fileId) {
                throw new Error("UUID метаданных не совпадает");
            }

            showJSON("metadata-output", metadata);
            if (metadata.blockchain_mode === "real") {
                if (metadata.audit_status === "confirmed") {
                    setChip("metadata-state", "Аудит зарегистрирован", "good");
                } else {
                    setChip("metadata-state", "Аудит не подтверждён", "warn");
                }
            } else {
                setChip("metadata-state", "Получены", "good");
            }
        });

    const reportTask = requestJSON(`/api/report/${safeId}`)
        .then(report => {
            showReport(report);
        });

    const [metadataResult, reportResult] =
        await Promise.allSettled([metadataTask, reportTask]);

    if (metadataResult.status === "rejected") {
        setChip("metadata-state", "Ошибка", "bad");

        el("metadata-output").textContent =
            metadataResult.reason.message;
    }

    if (reportResult.status === "rejected") {
        setChip("report-state", "Ошибка", "bad");

        el("report-summary").textContent =
            "AI-отчёт недоступен";

        el("report-output").textContent =
            reportResult.reason.message;
    }

    return [metadataResult, reportResult]
        .filter(result => result.status === "fulfilled")
        .length;
}

function showDetailsStatus(count, uploaded = false) {
    const prefix = uploaded ? "Журнал загружен. " : "";

    if (count === 2) {
        setStatus(prefix + "Все данные получены.", "good");
    } else if (count === 1) {
        setStatus(
            prefix + "Часть данных недоступна.",
            "warn"
        );
    } else {
        setStatus(
            prefix + "Не удалось получить данные.",
            "bad"
        );
    }
}


el("upload-form").addEventListener("submit", event => {
    event.preventDefault();

    runTask(async () => {
        validateFile(selectedFile);

        const formData = new FormData();
        formData.append("file", selectedFile);

        clearResults();
        fileIdInput.value = "";

        setStatus("Загрузка и AI-анализ...");

        let fileId;
        let auditStatus = null;

        try {
            const result = await requestJSON("/api/upload", {
                method: "POST",
                body: formData,
                timeoutMs: 240000
            });

            fileId = validateFileId(result.file_id);
            if (result.blockchain_mode === "real") {
                auditStatus = result.audit_status;
            }
        } catch (error) {
            if (error.fileId) {
                fileIdInput.value = error.fileId;
                clearSelection();
                await loadDetails(error.fileId);
                setStatus("Локальная загрузка сохранена. Статус аудита не подтверждён; не повторяйте загрузку.", "warn");
                return;
            }
            throw new Error(
                `Получение UUID не подтверждено: ${error.message}. ` +
                `Проверьте backend перед повторной загрузкой.`
            );
        }

        fileIdInput.value = fileId;
        clearSelection();

        const count = await loadDetails(fileId);

        if (auditStatus && auditStatus !== "confirmed") {
            setStatus("Журнал сохранён. Аудит не подтверждён; не повторяйте загрузку.", "warn");
        } else {
            showDetailsStatus(count, true);
        }
    });
});

el("load-button").addEventListener("click", () => {
    runTask(async () => {
        const fileId = validateFileId(fileIdInput.value);

        fileIdInput.value = fileId;

        clearResults();

        const count = await loadDetails(fileId);

        showDetailsStatus(count);
    });
});

fileIdInput.addEventListener("input", () => {
    clearResults();
    setStatus("");
});


function showMode(id, mode) {
    switch (mode) {
        case "real":
            setChip(id, "REAL", "good");
            break;

        case "mock":
            setChip(id, "MOCK", "warn");
            break;

        case "off":
            setChip(id, "OFF", "neutral");
            break;

        default:
            setChip(id, "Неизвестно", "warn");
    }
}

async function loadServiceInfo() {
    setChip("backend-state", "Проверяется");
    setChip("ai-state", "Неизвестно");
    setChip("chain-state", "Неизвестно");

    try {
        const info = await requestJSON("/api/info");

        setChip("backend-state", "ONLINE", "good");

        showMode("ai-state", info.ai_mode);
        showMode("chain-state", info.blockchain_mode);
        activeBlockchainMode = info.blockchain_mode;
        el("chain-title").textContent = info.blockchain_mode === "real"
            ? "Hyperledger Besu" : info.blockchain_mode === "mock"
                ? "Mock Blockchain" : "Реестр аудита";
        el("chain-notice").textContent = info.blockchain_mode === "real"
            ? "Проверка по подтверждённой транзакции и записи AuditRegistry. Не заменяет проверку подлинности происхождения журнала."
            : info.blockchain_mode === "mock"
                ? "Mock Blockchain — симуляция реестра, а не настоящее блокчейн-подтверждение."
                : "Реестр отключён.";

        showJSON("service-info", info);

        setStatus("Состояние сервиса обновлено", "good");
    } catch (error) {
        activeBlockchainMode = null;
        setChip("backend-state", "API недоступен", "bad");
        setChip("ai-state", "Неизвестно", "warn");
        setChip("chain-state", "Неизвестно", "warn");

        el("service-info").textContent = error.message;

        throw error;
    }
}

el("refresh-status").addEventListener("click", () => {
    runTask(loadServiceInfo);
});


function integrityText(value) {
    if (value === true) return "хеш совпадает";
    if (value === false) return "хеш не совпадает";

    return "не подтверждено";
}

function showVerification(check, result, fileId) {
    const expectedSource = check === blockchainCheck
        ? (activeBlockchainMode === "real" ? "besu_registry"
            : activeBlockchainMode === "mock" ? "mock_registry" : null)
        : check.source;

    if (!expectedSource || result.verification_source !== expectedSource) {
        throw new Error("Неизвестный источник эталона");
    }

    if (validateFileId(result.file_id) !== fileId) {
        throw new Error("UUID результата проверки не совпадает");
    }

    if (
        expectedSource !== "besu_registry" &&
        result.blockchain_verified !== false
    ) {
        throw new Error("Некорректный статус Mock Blockchain");
    }

    const confirmed =
        result.overall_integrity === true &&
        result.file_integrity === true &&
        result.report_integrity === true;

    const violated =
        result.overall_integrity === false ||
        result.file_integrity === false ||
        result.report_integrity === false;

    if (expectedSource === "besu_registry") {
        if (result.audit_status !== "confirmed" ||
            typeof result.blockchain_verified !== "boolean" ||
            result.blockchain_verified !== confirmed) {
            throw new Error("Некорректное подтверждение Besu");
        }
    }

    if (violated) {
        setChip(check.state, "Нарушено", "bad");
    } else if (confirmed) {
        setChip(check.state, "Хеши совпадают", "good");
    } else {
        setChip(check.state, "Не подтверждено", "warn");
    }

    const time = new Date().toLocaleTimeString("ru-RU");

    el(check.summary).textContent =
        `Журнал: ${integrityText(result.file_integrity)}. ` +
        `Отчёт: ${integrityText(result.report_integrity)}. ` +
        `Ответ получен в ${time}.`;

    showJSON(check.output, result);
}

async function verify(check) {
    resetCheck(check);
    setChip(check.state, "Проверяется");

    try {
        const fileId = validateFileId(fileIdInput.value);

        const result = await requestJSON(
            `/api/${check.endpoint}/${encodeURIComponent(fileId)}`,
            {timeoutMs: 60000}
        );

        showVerification(check, result, fileId);

        setStatus("Ответ проверки получен");
    } catch (error) {
        setChip(check.state, "Не подтверждено", "warn");

        el(check.summary).textContent =
            `Проверку завершить невозможно: ${error.message}`;

        el(check.output).textContent = error.message;

        throw error;
    }
}

el("verify-local").addEventListener("click", () => {
    runTask(() => verify(localCheck));
});

el("verify-blockchain").addEventListener("click", () => {
    runTask(() => verify(blockchainCheck));
});


el("copy-id").addEventListener("click", () => {
    runTask(async () => {
        const fileId = validateFileId(fileIdInput.value);

        if (!navigator.clipboard) {
            throw new Error(
                "Буфер обмена недоступен. " +
                "Скопируйте UUID вручную."
            );
        }

        try {
            await navigator.clipboard.writeText(fileId);

            setStatus("UUID скопирован", "good");
        } catch {
            throw new Error(
                "Браузер запретил доступ к буферу обмена. " +
                "Скопируйте UUID вручную."
            );
        }
    });
});

updateControls();
runTask(loadServiceInfo);
