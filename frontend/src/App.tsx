"use client"

import React, { useRef, useEffect, useState } from "react"
import { motion } from "framer-motion"
import { Sparkles, ArrowRight, Cpu, Presentation, Brain, Volume2, Timer, Layout, Tv, Zap } from "lucide-react"
import { FadeIn } from "./FadeIn"
import { LandingCarousel } from "./Carousel"
import { siteConfig } from "./data"

// Combined slide layouts, presentation mockups, and AI graphical outputs for Row 1
const row1Items = [
  { type: "slide" as const, num: "01", title: "Introduction to Neural Nets", bullets: ["Brief history of perceptrons", "Defining weights and biases", "Activation functions overview"] },
  { type: "image" as const, src: siteConfig.assets + "/ppt_slide_mockup.png", caption: "PPT Slide Mockup" },
  { type: "slide" as const, num: "02", title: "Activation Functions", bullets: ["Sigmoid vs ReLU functions", "Vanishing gradient problem", "Leaky ReLU modifications"] },
  { type: "image" as const, src: "https://images.unsplash.com/photo-1516321318423-f06f85e504b3?auto=format&fit=crop&q=80&w=600", caption: "Diagram Analysis" },
  { type: "slide" as const, num: "03", title: "Gradient Descent Optimization", bullets: ["Cost function minimization", "Learning rate selection", "Stochastic Gradient Descent (SGD)"] },
  { type: "image" as const, src: "https://images.unsplash.com/photo-1517245386807-bb43f82c33c4?auto=format&fit=crop&q=80&w=600", caption: "Classroom Projection" }
]

// Combined audio timelines, synthesized narrations, and video mockups for Row 2
const row2Items = [
  { type: "script" as const, voice: "Female voice", script: "Welcome back. In this lecture, we explore the origins of artificial neural networks, beginning with the simple perceptron model introduced in..." },
  { type: "image" as const, src: siteConfig.assets + "/lecture_video_mockup.png", caption: "Converted Video Player" },
  { type: "script" as const, voice: "Female voice", script: "Next, we examine activation functions, which introduce non-linearities into our neural network mapping, allowing it to learn complex boundary relationships..." },
  { type: "image" as const, src: "https://images.unsplash.com/photo-1544717305-2782549b5136?auto=format&fit=crop&q=80&w=600", caption: "Narration Sync" },
  { type: "script" as const, voice: "Female voice", script: "Optimization is key. We rely on gradient descent to step-by-step update our weights, adjusting our parameters to minimize total calculation error..." },
  { type: "image" as const, src: "https://images.unsplash.com/photo-1456513080510-7bf3a84b82f8?auto=format&fit=crop&q=80&w=600", caption: "Timeline Alignment" }
]

const duplicatedRow1 = [...row1Items, ...row1Items, ...row1Items]
const duplicatedRow2 = [...row2Items, ...row2Items, ...row2Items]

function ConvertButton() {
  return (
    <a
      href={siteConfig.workspaceUrl}
      className="rounded-full font-medium uppercase tracking-widest text-white text-[10px] sm:text-xs cursor-pointer relative overflow-hidden transition-all duration-300 hover:scale-105 active:scale-95 ml-3 md:ml-6"
      style={{
        padding: "8px 20px",
        background: "linear-gradient(123deg, #0F172A 7%, #1E293B 37%, #475569 72%, #84CAFF 100%)",
        boxShadow: "0px 2px 2px rgba(132, 202, 255, 0.2), 2px 2px 6px #475569 inset",
        outline: "1px solid white",
        outlineOffset: "-2px",
      }}
    >
      Start Now
    </a>
  )
}

export default function LandingPage() {

  // Marquee scroll physics
  const marqueeRef = useRef<HTMLDivElement>(null)
  const [marqueeOffset, setMarqueeOffset] = useState(0)

  useEffect(() => {
    const handleScroll = () => {
      if (!marqueeRef.current) return
      const rect = marqueeRef.current.getBoundingClientRect()
      const sectionTop = rect.top + window.scrollY
      const currentOffset = (window.scrollY - sectionTop + window.innerHeight) * 0.3
      setMarqueeOffset(currentOffset)
    }

    window.addEventListener("scroll", handleScroll, { passive: true })
    return () => window.removeEventListener("scroll", handleScroll)
  }, [])

  const row1X = marqueeOffset - 200
  const row2X = -(marqueeOffset - 200)

  return (
    <div className="relative min-h-screen bg-[#0C0C0C] text-[#D7E2EA] overflow-hidden select-none" style={{ overflowX: "clip" }}>
      {/* Navbar */}
      <nav className="fixed inset-x-0 top-0 z-[100] flex h-16 sm:h-24 items-center justify-between bg-[#0C0C0C] px-5 sm:px-8 md:px-10">
        <span className="font-bold text-white tracking-widest text-lg sm:text-xl flex items-center gap-1.5">
          <Sparkles className="w-4 h-4 text-primary animate-pulse" /> {siteConfig.name}
        </span>
        <div className="flex items-center gap-4 sm:gap-8 md:gap-12">
          {["About", "Features"].map((link) => (
            <a
              key={link}
              href={`#${link.toLowerCase()}`}
              className="hidden sm:block text-[#D7E2EA] font-medium uppercase tracking-wider text-xs sm:text-sm md:text-base hover:opacity-70 transition-all duration-200"
            >
              {link}
            </a>
          ))}
          <ConvertButton />
        </div>
      </nav>

      <motion.div
        initial={false}
        animate={{ opacity: 1, scale: 1 }}
        transition={{ duration: 1.2, ease: [0.16, 1, 0.3, 1] }}
        className="relative"
      >
        {/* ================= HERO SECTION ================= */}
        <section id="hero" className="pt-16 sm:pt-24 relative w-full min-h-svh flex flex-col justify-between z-10 px-5 sm:px-8 md:px-10 overflow-hidden">
          {/* Heading wrapper with AI Robot & Orbiting Animation */}
          <div className="flex items-center justify-center relative w-full my-auto py-6 select-none">
            <div className="relative w-full max-w-[min(1050px,98svh)] aspect-[1024/682] [container-type:inline-size] flex items-center justify-center">
              
              {/* Highlight Reference Image with seamless edge-fading mask */}
              <img
                src={siteConfig.assets + "/robot_projection.jpg"}
                alt="AI Assistant"
                className="w-full h-full object-cover rounded-3xl opacity-90"
                style={{
                  maskImage: "linear-gradient(to right, transparent 0%, black 10%, black 90%, transparent 100%), linear-gradient(to bottom, transparent 0%, black 10%, black 90%, transparent 100%)",
                  WebkitMaskImage: "linear-gradient(to right, transparent 0%, black 10%, black 90%, transparent 100%), linear-gradient(to bottom, transparent 0%, black 10%, black 90%, transparent 100%)",
                  maskComposite: "intersect",
                  WebkitMaskComposite: "source-in"
                }}
              />
              
              {/* Subtle Glowing Blue Visor Overlay (Visor is on the right-hand side of this image) */}
              <motion.div
                animate={{
                  opacity: [0.4, 0.9, 0.4, 0.8, 0.4, 0.9, 0.4],
                  scale: [0.98, 1.05, 0.98, 1.02, 0.98, 1.05, 0.98]
                }}
                transition={{
                  duration: 4,
                  repeat: Infinity,
                  ease: "easeInOut"
                }}
                className="absolute w-3 h-3 sm:w-4 sm:h-4 bg-[#00F2FE] rounded-full blur-[2px] shadow-[0_0_10px_#00F2FE] z-20 pointer-events-none"
                style={{ right: "19.8%", top: "18.2%" }}
              />

              {/* Glowing Laser/Hologram source overlay in the palm area */}
              <motion.div
                animate={{
                  opacity: [0.5, 1, 0.5, 0.9, 0.5, 1, 0.5]
                }}
                transition={{
                  duration: 2,
                  repeat: Infinity,
                  ease: "easeInOut"
                }}
                className="absolute w-6 h-6 bg-[#84CAFF] rounded-full blur-[8px] opacity-75 z-20 pointer-events-none"
                style={{ left: "34.8%", top: "67.5%" }}
              />

              {/* Volumetric Hologram Light Ray Overlay (renders at z-index 50, between front and back cards) */}
              <img
                src={siteConfig.assets + "/hologram_beam.png"}
                alt="Hologram Beam Overlay"
                className="absolute pointer-events-none mix-blend-screen opacity-90 select-none"
                style={{
                  left: "17%",
                  top: "22%",
                  width: "360px",
                  height: "280px",
                  zIndex: 50,
                  maskImage: "linear-gradient(to bottom, transparent 0%, black 20%, black 80%, transparent 100%)",
                  WebkitMaskImage: "linear-gradient(to bottom, transparent 0%, black 20%, black 80%, transparent 100%)"
                }}
              />

              {/* Dynamic 3D Rotating Slide Carousel */}
              <LandingCarousel />
            </div>
          </div>

          <div className="relative z-30 pb-10 text-center">
            <h1 className="text-3xl sm:text-4xl md:text-5xl font-semibold tracking-tight text-white">
              Turn your slides into <span className="text-primary">narrated lessons</span>
            </h1>
            <a className="mt-5 inline-flex items-center gap-2 font-medium text-primary hover:text-white" href={siteConfig.workspaceUrl}>
              Open StudySync <ArrowRight size={18} />
            </a>
          </div>
        </section>

        {/* ================= MARQUEE SECTION ================= */}
        <section ref={marqueeRef} className="relative bg-[#0C0C0C] pt-24 sm:pt-32 md:pt-40 pb-12 overflow-hidden z-20">
          <div className="flex flex-col gap-4">
            {/* Row 1 -> Scrolls Slides (Right) */}
            <div className="overflow-hidden">
              <div 
                className="flex gap-3 transition-transform duration-100 ease-out" 
                style={{ transform: `translate3d(${row1X}px, 0px, 0px)`, willChange: "transform" }}
              >
                {duplicatedRow1.map((item, i) => {
                  if (item.type === "slide") {
                    return (
                      <div key={i} className="w-[420px] h-[270px] shrink-0 rounded-2xl bg-white/[0.01] border border-white/[0.05] p-6 flex flex-col justify-between text-left backdrop-blur-sm select-none">
                        <div>
                          <div className="flex justify-between items-center text-[10px] font-mono text-primary uppercase tracking-widest mb-4">
                            <span>Slide {item.num}</span>
                            <span className="flex items-center gap-1"><Presentation className="w-3 h-3" /> Outline parsed</span>
                          </div>
                          <h4 className="text-base font-bold text-white uppercase mb-3 tracking-wide">{item.title}</h4>
                          <ul className="space-y-1.5">
                            {item.bullets.map((b, idx) => (
                              <li key={idx} className="text-xs text-[#D7E2EA]/60 flex items-start gap-1.5">
                                <span className="text-primary mt-1">&bull;</span>
                                <span>{b}</span>
                              </li>
                            ))}
                          </ul>
                        </div>
                        <div className="flex justify-between items-center text-[9px] font-mono text-white/30 border-t border-white/[0.03] pt-3">
                          <span>PRESENTATION</span>
                          <span>READY</span>
                        </div>
                      </div>
                    )
                  } else {
                    return (
                      <div key={i} className="w-[420px] h-[270px] shrink-0 rounded-2xl overflow-hidden bg-gradient-to-br from-slate-800 to-slate-950 border border-white/[0.04] relative group">
                        <img src={item.src} alt="" onError={e => { e.currentTarget.style.visibility = "hidden" }} className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-500" />
                        <div className="absolute inset-0 bg-gradient-to-t from-black/80 via-transparent to-transparent" />
                        <div className="absolute bottom-4 left-4 right-4 flex justify-between items-center">
                          <span className="text-[10px] font-mono text-[#D7E2EA]/90 uppercase tracking-wider bg-black/60 px-2.5 py-1 rounded-full border border-white/10">
                            {item.caption}
                          </span>
                        </div>
                      </div>
                    )
                  }
                })}
              </div>
            </div>

            {/* Row 2 -> Scrolls Scripts (Left) */}
            <div className="overflow-hidden">
              <div 
                className="flex gap-3 transition-transform duration-100 ease-out" 
                style={{ transform: `translate3d(${row2X}px, 0px, 0px)`, willChange: "transform" }}
              >
                {duplicatedRow2.map((item, i) => {
                  if (item.type === "script") {
                    return (
                      <div key={i} className="w-[420px] h-[270px] shrink-0 rounded-2xl bg-white/[0.01] border border-white/[0.05] p-6 flex flex-col justify-between text-left backdrop-blur-sm select-none">
                        <div>
                          <div className="flex justify-between items-center text-[10px] font-mono text-[#00F2FE] uppercase tracking-widest mb-4">
                            <span>Voice narration</span>
                            <span className="flex items-center gap-1"><Cpu className="w-3 h-3 animate-pulse" /> {item.voice}</span>
                          </div>
                          <p className="text-xs font-serif italic text-[#D7E2EA]/75 leading-relaxed">
                            &quot;{item.script}&quot;
                          </p>
                        </div>
                        {/* Animated Waveform */}
                        <div className="flex justify-between items-end border-t border-white/[0.03] pt-3">
                          <div className="flex gap-1 items-end h-6">
                            {[20, 45, 15, 60, 30, 80, 50, 95, 25, 70, 40].map((h, idx) => (
                              <div
                                key={idx}
                                className="w-1 bg-[#00F2FE]/40 rounded-full"
                                style={{ height: `${h * 0.25}px` }}
                              />
                            ))}
                          </div>
                          <span className="text-[9px] font-mono text-white/30">TTS-SYNTHESIZER</span>
                        </div>
                      </div>
                    )
                  } else {
                    return (
                      <div key={i} className="w-[420px] h-[270px] shrink-0 rounded-2xl overflow-hidden bg-gradient-to-br from-slate-800 to-slate-950 border border-white/[0.04] relative group">
                        <img src={item.src} alt="" onError={e => { e.currentTarget.style.visibility = "hidden" }} className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-500" />
                        <div className="absolute inset-0 bg-gradient-to-t from-black/80 via-transparent to-transparent" />
                        <div className="absolute bottom-4 left-4 right-4 flex justify-between items-center">
                          <span className="text-[10px] font-mono text-[#00F2FE] uppercase tracking-wider bg-black/60 px-2.5 py-1 rounded-full border border-white/10">
                            {item.caption}
                          </span>
                        </div>
                      </div>
                    )
                  }
                })}
              </div>
            </div>
          </div>
        </section>

        {/* ================= ABOUT SECTION ================= */}
        <section id="about" className="scroll-mt-16 sm:scroll-mt-24 relative min-h-svh grid grid-cols-2 content-center items-center gap-y-8 md:gap-y-12 px-[6vw] py-12 md:py-16 bg-[#0C0C0C] overflow-hidden z-20">
          
          {/* The artwork has its own rows, with room for the 8px floating animation. */}
          <motion.div
            animate={{ y: [0, -8, 0] }}
            transition={{ duration: 6, repeat: Infinity, ease: "easeInOut" }}
            aria-hidden="true"
            className="relative row-start-1 col-start-1 justify-self-start pointer-events-none w-[clamp(70px,10vw,160px)] aspect-square flex items-center justify-center"
          >
            {/* Ice blue shining aura */}
            <motion.div
              animate={{ opacity: [0.15, 0.35, 0.15], scale: [0.8, 1.1, 0.8] }}
              transition={{ duration: 5, repeat: Infinity, ease: "easeInOut" }}
              className="absolute w-[60%] h-[60%] bg-[#84CAFF] rounded-full blur-[20px] sm:blur-[30px]"
            />
            <img src="https://shrug-person-78902957.figma.site/_components/v2/ebb2b8f25d8e24d5f0a5ca8af4c950de81aa2fd7/moon_icon.11395d36.png" alt="Moon 3D" onError={e => e.currentTarget.hidden = true} className="relative z-10 w-full h-full object-contain" />
          </motion.div>

          <motion.div
            animate={{ y: [0, 8, 0] }}
            transition={{ duration: 7, repeat: Infinity, ease: "easeInOut", delay: 1 }}
            aria-hidden="true"
            className="relative row-start-4 col-start-1 justify-self-start ml-[4vw] pointer-events-none w-[clamp(70px,10vw,160px)] aspect-square flex items-center justify-center"
          >
            {/* Violet/Indigo shining aura */}
            <motion.div
              animate={{ opacity: [0.12, 0.28, 0.12], scale: [0.85, 1.15, 0.85] }}
              transition={{ duration: 5.5, repeat: Infinity, ease: "easeInOut", delay: 0.5 }}
              className="absolute w-[60%] h-[60%] bg-[#B44AFF] rounded-full blur-[20px] sm:blur-[30px]"
            />
            <img src="https://shrug-person-78902957.figma.site/_components/v2/ebb2b8f25d8e24d5f0a5ca8af4c950de81aa2fd7/p59_1.4659672e.png" alt="3D Ring" onError={e => e.currentTarget.hidden = true} className="relative z-10 w-full h-full object-contain" />
          </motion.div>

          <motion.div
            animate={{ y: [0, 8, 0] }}
            transition={{ duration: 6.5, repeat: Infinity, ease: "easeInOut", delay: 0.5 }}
            aria-hidden="true"
            className="relative row-start-1 col-start-2 justify-self-end pointer-events-none w-[clamp(70px,10vw,160px)] aspect-square flex items-center justify-center"
          >
            {/* Violet/Indigo shining aura */}
            <motion.div
              animate={{ opacity: [0.15, 0.32, 0.15], scale: [0.8, 1.1, 0.8] }}
              transition={{ duration: 4.8, repeat: Infinity, ease: "easeInOut", delay: 0.2 }}
              className="absolute w-[60%] h-[60%] bg-[#B44AFF] rounded-full blur-[20px] sm:blur-[30px]"
            />
            <img src="https://shrug-person-78902957.figma.site/_components/v2/ebb2b8f25d8e24d5f0a5ca8af4c950de81aa2fd7/lego_icon-1.703bb594.png" alt="Lego 3D" onError={e => e.currentTarget.hidden = true} className="relative z-10 w-full h-full object-contain" />
          </motion.div>

          <motion.div
            animate={{ y: [0, -8, 0] }}
            transition={{ duration: 7.5, repeat: Infinity, ease: "easeInOut", delay: 1.5 }}
            aria-hidden="true"
            className="relative row-start-4 col-start-2 justify-self-end mr-[4vw] pointer-events-none w-[clamp(70px,10vw,160px)] aspect-square flex items-center justify-center"
          >
            {/* Violet/Indigo shining aura */}
            <motion.div
              animate={{ opacity: [0.12, 0.28, 0.12], scale: [0.85, 1.15, 0.85] }}
              transition={{ duration: 5.8, repeat: Infinity, ease: "easeInOut", delay: 0.8 }}
              className="absolute w-[60%] h-[60%] bg-[#B44AFF] rounded-full blur-[20px] sm:blur-[30px]"
            />
            <img src="https://shrug-person-78902957.figma.site/_components/v2/ebb2b8f25d8e24d5f0a5ca8af4c950de81aa2fd7/Group_134-1.2e04f3ce.png" alt="3D Block Group" onError={e => e.currentTarget.hidden = true} className="relative z-10 w-full h-full object-contain" />
          </motion.div>

          {/* Heading */}
          <FadeIn delay={0} y={12} className="row-start-2 col-span-2 relative z-10">
            <h2 className="hero-heading text-center font-black uppercase leading-none tracking-tight text-[clamp(2rem,7.5vw,9rem)]">
              About StudySync
            </h2>
          </FadeIn>

          {/* Static Fade-In Text Paragraph */}
          <div className="row-start-3 col-span-2 relative z-10 justify-self-center max-w-[620px] text-center px-2">
            <motion.p
              initial={{ opacity: 0, y: 15 }}
              whileInView={{ opacity: 0.85, y: 0 }}
              viewport={{ once: true, margin: "0px" }}
              transition={{ duration: 0.8, ease: "easeOut" }}
              className="text-[#D7E2EA] font-medium leading-relaxed text-sm sm:text-base md:text-lg lg:text-xl"
            >
              Upload a PowerPoint or PDF. StudySync turns the whole deck into one narrated video. Pause to ask a question, review the notes, or take a quiz before moving on.
            </motion.p>
          </div>
        </section>

        {/* ================= FEATURES BENTO GRID SECTION ================= */}
        <section id="features" className="scroll-mt-16 sm:scroll-mt-24 relative bg-[#0C0C0C] rounded-t-[40px] sm:rounded-t-[50px] md:rounded-t-[60px] pt-24 pb-24 px-5 sm:px-8 md:px-10 z-20">
          <div className="max-w-5xl mx-auto">
            
            {/* Heading */}
            <div className="text-center mb-16 md:mb-20">
              <span className="text-xs font-mono uppercase text-[#84CAFF] tracking-widest font-bold block mb-3">Capabilities</span>
              <h2 className="hero-heading font-black uppercase leading-none tracking-tight text-[11vw] sm:text-[10vw] md:text-[9vw] lg:text-[8vw]">
                Core Features
              </h2>
            </div>

            {/* Bento Grid */}
            <div className="grid grid-cols-1 md:grid-cols-6 gap-5">
              
              {/* Card 1: AI Scripting (Col Span 2 of 6) */}
              <div className="rounded-3xl border border-white/10 p-6 md:p-8 flex flex-col justify-between h-[280px] sm:h-[320px] md:col-span-2 transition-all duration-300 hover:border-white/20 hover:shadow-[0_20px_50px_rgba(132,202,255,0.05)]" style={{ background: "rgba(10,10,10,0.7)" }}>
                <div>
                  <div className="w-10 h-10 rounded-xl bg-[#84CAFF]/10 flex items-center justify-center mb-6 border border-[#84CAFF]/20">
                    <Brain className="w-5 h-5 text-[#84CAFF]" />
                  </div>
                  <h3 className="text-lg font-bold text-white uppercase mb-2">AI Scripting Engine</h3>
                  <p className="text-xs text-[#D7E2EA]/60 leading-relaxed">
                    StudySync uses the text and visuals on each slide to write a short explanation.
                  </p>
                </div>
                <div className="flex justify-between items-center text-[10px] font-mono text-[#84CAFF]/50 border-t border-white/[0.04] pt-4">
                  <span>SLIDE ANALYSIS</span>
                  <span>AI</span>
                </div>
              </div>

              {/* Card 2: Neural TTS (Col Span 4 of 6) */}
              <div className="rounded-3xl border border-white/10 p-6 md:p-8 flex flex-col justify-between h-[280px] sm:h-[320px] md:col-span-4 transition-all duration-300 hover:border-white/20 hover:shadow-[0_20px_50px_rgba(132,202,255,0.05)]" style={{ background: "rgba(10,10,10,0.7)" }}>
                <div className="flex flex-col md:flex-row md:items-center justify-between gap-6 h-full">
                  <div className="flex flex-col justify-between h-full md:w-1/2">
                    <div>
                      <div className="w-10 h-10 rounded-xl bg-[#84CAFF]/10 flex items-center justify-center mb-6 border border-[#84CAFF]/20">
                        <Volume2 className="w-5 h-5 text-[#84CAFF]" />
                      </div>
                      <h3 className="text-lg font-bold text-white uppercase mb-2">Neural Narration</h3>
                      <p className="text-xs text-[#D7E2EA]/60 leading-relaxed">
                        Listen to Heart narrate the lesson in English and adjust the playback speed.
                      </p>
                    </div>
                    <div className="hidden md:flex justify-between items-center text-[10px] font-mono text-[#84CAFF]/50 border-t border-white/[0.04] pt-4">
                      <span>VOICE-SYNTHESIS</span>
                      <span>ACTIVE</span>
                    </div>
                  </div>
                  <div className="flex-grow flex items-center justify-center bg-white/[0.02] border border-white/[0.04] rounded-2xl p-4 h-full min-h-[120px]">
                    {/* Simulated Waveform animation */}
                    <div className="flex items-end gap-1.5 h-12">
                      {[30, 75, 45, 90, 60, 100, 80, 50, 95, 70, 40].map((h, i) => (
                        <motion.div
                          key={i}
                          animate={{ height: [`${h * 0.2}px`, `${h * 0.45}px`, `${h * 0.2}px`] }}
                          transition={{ duration: 1.5 + (i * 0.1), repeat: Infinity, ease: "easeInOut" }}
                          className="w-1.5 bg-[#84CAFF]/40 rounded-full"
                          style={{ height: `${h * 0.45}px` }}
                        />
                      ))}
                    </div>
                  </div>
                </div>
              </div>

              {/* Card 3: Visual Syncing (Col Span 4 of 6) */}
              <div className="rounded-3xl border border-white/10 p-6 md:p-8 flex flex-col justify-between h-[280px] sm:h-[320px] md:col-span-4 transition-all duration-300 hover:border-white/20 hover:shadow-[0_20px_50px_rgba(132,202,255,0.05)]" style={{ background: "rgba(10,10,10,0.7)" }}>
                <div className="flex flex-col md:flex-row md:items-center justify-between gap-6 h-full">
                  <div className="flex flex-col justify-between h-full md:w-1/2">
                    <div>
                      <div className="w-10 h-10 rounded-xl bg-[#84CAFF]/10 flex items-center justify-center mb-6 border border-[#84CAFF]/20">
                        <Timer className="w-5 h-5 text-[#84CAFF]" />
                      </div>
                      <h3 className="text-lg font-bold text-white uppercase mb-2">Automated Time Alignment</h3>
                      <p className="text-xs text-[#D7E2EA]/60 leading-relaxed">
                        Each slide stays on screen for its full explanation before the next video starts.
                      </p>
                    </div>
                    <div className="hidden md:flex justify-between items-center text-[10px] font-mono text-[#84CAFF]/50 border-t border-white/[0.04] pt-4">
                      <span>TIMELINE-SYNC</span>
                      <span>AUTO</span>
                    </div>
                  </div>
                  <div className="flex-grow flex flex-col justify-center gap-3 bg-white/[0.02] border border-white/[0.04] rounded-2xl p-4 h-full min-h-[120px] text-left">
                    <div className="h-2 w-full bg-white/[0.05] rounded-full relative overflow-hidden">
                      <motion.div animate={{ left: ["-100%", "100%"] }} transition={{ duration: 4, repeat: Infinity, ease: "linear" }} className="absolute inset-y-0 w-1/3 bg-gradient-to-r from-transparent via-[#84CAFF]/40 to-transparent" />
                    </div>
                    <div className="flex justify-between text-[9px] font-mono text-white/30 uppercase">
                      <span>00:00 - Slide 1</span>
                      <span>00:14 - Slide 2</span>
                      <span>00:32 - End</span>
                    </div>
                  </div>
                </div>
              </div>

              {/* Card 4: Template Design (Col Span 2 of 6) */}
              <div className="rounded-3xl border border-white/10 p-6 md:p-8 flex flex-col justify-between h-[280px] sm:h-[320px] md:col-span-2 transition-all duration-300 hover:border-white/20 hover:shadow-[0_20px_50px_rgba(132,202,255,0.05)]" style={{ background: "rgba(10,10,10,0.7)" }}>
                <div>
                  <div className="w-10 h-10 rounded-xl bg-[#84CAFF]/10 flex items-center justify-center mb-6 border border-[#84CAFF]/20">
                    <Layout className="w-5 h-5 text-[#84CAFF]" />
                  </div>
                  <h3 className="text-lg font-bold text-white uppercase mb-2">Study Notes</h3>
                  <p className="text-xs text-[#D7E2EA]/60 leading-relaxed">
                    Review the main idea and key points from each slide, then download a PDF for revision.
                  </p>
                </div>
                <div className="flex justify-between items-center text-[10px] font-mono text-[#84CAFF]/50 border-t border-white/[0.04] pt-4">
                  <span>SLIDE NOTES</span>
                  <span>READY</span>
                </div>
              </div>

              {/* Card 5: HD Export (Col Span 3 of 6) */}
              <div className="rounded-3xl border border-white/10 p-6 md:p-8 flex flex-col justify-between h-[280px] sm:h-[320px] md:col-span-3 transition-all duration-300 hover:border-white/20 hover:shadow-[0_20px_50px_rgba(132,202,255,0.05)]" style={{ background: "rgba(10,10,10,0.7)" }}>
                <div>
                  <div className="w-10 h-10 rounded-xl bg-[#84CAFF]/10 flex items-center justify-center mb-6 border border-[#84CAFF]/20">
                    <Tv className="w-5 h-5 text-[#84CAFF]" />
                  </div>
                  <h3 className="text-lg font-bold text-white uppercase mb-2">Slide Quizzes</h3>
                  <p className="text-xs text-[#D7E2EA]/60 leading-relaxed">
                    Check your understanding with five randomized questions per attempt and an explanation for each answer.
                  </p>
                </div>
                <div className="flex justify-between items-center text-[10px] font-mono text-[#84CAFF]/50 border-t border-white/[0.04] pt-4">
                  <span>QUIZ</span>
                  <span>5 QUESTIONS</span>
                </div>
              </div>

              {/* Card 6: Smart Graphics (Col Span 3 of 6) */}
              <div className="rounded-3xl border border-white/10 p-6 md:p-8 flex flex-col justify-between h-[280px] sm:h-[320px] md:col-span-3 transition-all duration-300 hover:border-white/20 hover:shadow-[0_20px_50px_rgba(132,202,255,0.05)]" style={{ background: "rgba(10,10,10,0.7)" }}>
                <div>
                  <div className="w-10 h-10 rounded-xl bg-[#84CAFF]/10 flex items-center justify-center mb-6 border border-[#84CAFF]/20">
                    <Zap className="w-5 h-5 text-[#84CAFF]" />
                  </div>
                  <h3 className="text-lg font-bold text-white uppercase mb-2">Ask a Tutor</h3>
                  <p className="text-xs text-[#D7E2EA]/60 leading-relaxed">
                    Ask about a diagram or request a simpler example based on the current slide.
                  </p>
                </div>
                <div className="flex justify-between items-center text-[10px] font-mono text-[#84CAFF]/50 border-t border-white/[0.04] pt-4">
                  <span>TUTOR CHAT</span>
                  <span>ACTIVE</span>
                </div>
              </div>

            </div>
          </div>
        </section>

        {/* ================= FOOTER SECTION ================= */}
        <footer id="contact" className="relative bg-[#0C0C0C] border-t border-white/[0.04] py-16 px-5 sm:px-8 md:px-10 z-20">
          <div className="max-w-5xl mx-auto flex flex-col sm:flex-row items-center justify-between gap-6">
            <span className="font-bold text-white tracking-wider text-sm flex items-center gap-1.5">
              <Sparkles className="w-4 h-4 text-primary" /> {siteConfig.name}
            </span>
            <div className="flex gap-8 text-xs text-muted-foreground font-mono">
              <p>&copy; StudySync. All rights reserved.</p>
            </div>
          </div>
        </footer>

      </motion.div>
    </div>
  )
}
