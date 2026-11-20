import { request } from "../../api/http";

/** 模組自己的 API 呼叫放在自己的 api.ts（K8），不加在共用的 api/ 裡。 */
export const getHello = () => request<{ message: string }>("/api/example/hello");
