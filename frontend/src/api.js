function isApplication(value) {
  return Number.isSafeInteger(value?.id) && value.id > 0 &&
    typeof value.status === "string" && value.status.trim() !== "" &&
    typeof value.created_at === "string" && Number.isFinite(Date.parse(value.created_at));
}

class ApiError extends Error {
  constructor(status) {
    super("API request failed");
    this.status = status;
  }
}

const isStats = data => Number.isSafeInteger(data?.total) && data.total >= 0;
const isHistory = data => Array.isArray(data) && data.every(isApplication);

async function request(path, options, validate) {
  const response = await fetch("/api/" + path, options);
  if (!response.ok) throw new ApiError(response.status);
  const data = await response.json();
  if (!validate(data)) throw new Error("Invalid API response");
  return data;
}

export async function readRegistry(path, signal) {
  const read = () => request(path, { signal }, path === "stats" ? isStats : isHistory);
  try {
    return await read();
  } catch (error) {
    const temporary = error instanceof TypeError || [502, 503, 504].includes(error.status);
    if (signal.aborted || !temporary) throw error;
    // Both attempts share the refresh deadline. Never replay a submission.
    await new Promise(resolve => setTimeout(resolve, 350));
    signal.throwIfAborted();
    return read();
  }
}

export function submitApplication() {
  return request("applications", { method: "POST", signal: AbortSignal.timeout(15000) }, isApplication);
}

export function submissionMessage(error) {
  if ([400, 403, 422].includes(error.status)) {
    return "Заявление отклонено. Откройте портал в новой вкладке и попробуйте ещё раз.";
  }
  if (error.status === 429) return "Слишком много запросов. Попробуйте позже.";
  const reason = error.name === "TimeoutError" ? "Время ожидания истекло." :
    error instanceof TypeError ? "Соединение прервано." : "Не удалось подтвердить отправку.";
  return reason + " Перед повторной подачей обновите список заявлений.";
}
