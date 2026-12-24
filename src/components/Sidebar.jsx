import React from "react";
import { Navigation } from "./Navigation";
import { useAppContext } from "../app/appContext";
import { getNavigationForRole } from "../utils/permissions";

export function Sidebar() {
  const { activeRole, currentUser } = useAppContext();
  const navItems = getNavigationForRole(activeRole);

  return <Navigation navItems={navItems} currentUser={currentUser} />;
}
