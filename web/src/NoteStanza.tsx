// I PDF dentro la stanza dal vivo: il ripiano dell'aula, o il PDF aperto con l'AI accanto. La chiamata va avanti.
import { useCallback, useEffect, useState } from 'react'
import { leggiAule } from './api.ts'
import type { Aula } from './api.ts'
import Appunti from './Appunti.tsx'
import { LeggiDocumento } from './DocumentoAperto.tsx'
import type { AllaLavagna, Meta } from './Lettore.tsx'
import { useAffiancati } from './schermo.ts'
import { messaggioDi } from './testi.ts'

interface ProprietaNote {
  idAula: string | null // cambia se entra qualcuno: il ripiano diventa quello di tutti, il PDF aperto resta aperto
  conPannello: boolean // le persone o la chat sono aperte di lato
  suLavagna?: AllaLavagna // manca a chi non può voltare pagina sulla lavagna
}

export default function NoteStanza({ idAula, conPannello, suLavagna }: ProprietaNote) {
  const affiancati = useAffiancati()
  const [aula, setAula] = useState<Aula | null>(null)
  const [errore, setErrore] = useState('')
  const [aperto, setAperto] = useState<{ id: string; inizio: Meta | null } | null>(null) // null = il ripiano

  const carica = useCallback(async () => {
    try {
      const aule = await leggiAule()
      const questa = aule.find((altra) => altra.id === idAula)
      if (questa === undefined) {
        setErrore("We can't find the PDFs of this room.")
        return
      }
      setAula(questa)
      setErrore('')
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
    }
  }, [idAula])

  useEffect(() => {
    const primo = setTimeout(carica, 0)
    return () => clearTimeout(primo)
  }, [carica])

  function apri(id: string, inizio: Meta | null) {
    setAperto({ id, inizio })
  }

  if (aperto !== null) {
    return (
      <LeggiDocumento
        key={aperto.id}
        id={aperto.id}
        inizio={aperto.inizio}
        affiancati={affiancati && !conPannello}
        torna="Back to the PDFs"
        suChiudi={() => setAperto(null)}
        apriAltro={apri}
        suRifatto={(nuovo) => apri(nuovo, null)}
        suLavagna={suLavagna}
      />
    )
  }
  if (errore !== '') {
    return (
      <div className="errore avviso" role="alert">
        <p>{errore}</p>
        <button className="bottone chiaro piccolo" onClick={carica}>
          Try again
        </button>
      </div>
    )
  }
  if (aula === null) {
    return (
      <p className="stanza-vuoto" role="status">
        Opening your notes…
      </p>
    )
  }
  return <Appunti aula={aula} apri={apri} dalVivo />
}
