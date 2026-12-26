import { createContext, useContext } from "react";
export const Scope = createContext(null);
export const useCase = () => useContext(Scope);
