import React from "react"
import { hydrateRoot } from "react-dom/client"
import LandingPage from "./src/App"
import "./src/App.css"

hydrateRoot(document.getElementById("root")!, <LandingPage />)
